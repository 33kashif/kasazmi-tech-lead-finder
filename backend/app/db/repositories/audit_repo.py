"""Repository managing historical website audits, duplicate-job guards, and Radar signal sync."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AuditLog, Company, OpportunityScore, OpportunitySignal, WebsiteAudit
from app.db.repositories.radar_repo import RadarRepository
from app.services.auditing.pdf_report import AUDIT_REPORTS_DIR, generate_audit_pdf

# Evidence-backed mapping from confirmed audit issue codes -> Opportunity Radar signals.
# Only confirmed issues award Radar points (respects `outdated_website` 25-pt cap in scoring.py).
_AUDIT_SIGNAL_RULES: dict[str, tuple[str, str, float, float]] = {
    "website_unreachable": (
        "audit_website_unreachable",
        "Website unreachable during automated audit",
        20.0,
        0.92,
    ),
    "missing_https": (
        "audit_missing_https",
        "Website is not served over HTTPS",
        18.0,
        0.98,
    ),
    "invalid_ssl": (
        "audit_invalid_ssl",
        "Invalid or expired SSL/TLS certificate",
        20.0,
        0.95,
    ),
    "missing_viewport": (
        "audit_missing_viewport",
        "Missing mobile viewport configuration",
        12.0,
        0.94,
    ),
    "mobile_overflow": (
        "audit_mobile_overflow",
        "Horizontal overflow on mobile viewport",
        12.0,
        0.92,
    ),
    "slow_performance": (
        "audit_slow_performance",
        "Low Lighthouse performance score (<50/100)",
        15.0,
        0.95,
    ),
    "missing_title": (
        "audit_missing_seo_metadata",
        "Missing critical SEO metadata (title)",
        8.0,
        0.95,
    ),
    "missing_meta_description": (
        "audit_missing_meta_description",
        "Missing SEO meta description",
        6.0,
        0.90,
    ),
    "broken_internal_links": (
        "audit_broken_internal_links",
        "Broken internal links detected",
        10.0,
        0.92,
    ),
    "mixed_content": (
        "audit_mixed_content",
        "Mixed HTTP/HTTPS content detected",
        8.0,
        0.95,
    ),
}


class DuplicateActiveAuditError(Exception):
    """Raised when an audit is already queued or running for the same company and URL."""


class AuditRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_queued_audit(
        self,
        company: Company,
        target_url: str,
        *,
        actor: str = "local_user",
    ) -> WebsiteAudit:
        """Insert a new historical audit row unless an identical active audit is running."""
        active = self._session.scalar(
            select(WebsiteAudit).where(
                WebsiteAudit.company_id == company.id,
                WebsiteAudit.audited_url == target_url,
                WebsiteAudit.audit_status.in_(["queued", "running"]),
            )
        )
        if active is not None:
            raise DuplicateActiveAuditError(
                "An audit is already queued or running for this company and URL."
            )

        audit = WebsiteAudit(
            company_id=company.id,
            audited_url=target_url,
            audit_engine="composite",
            audit_status="queued",
            source_url=target_url,
            is_mock=company.is_mock,
            audited_at=datetime.now(timezone.utc),
        )
        self._session.add(audit)
        self._session.flush()
        self._session.add(
            AuditLog(
                actor=actor,
                action="audit.queued",
                entity_type="website_audit",
                entity_id=audit.id,
                details_json={"company_id": company.id, "url": target_url},
                is_mock=company.is_mock,
            )
        )
        self._session.commit()
        self._session.refresh(audit)
        return audit

    def mark_running(self, audit_id: str) -> WebsiteAudit | None:
        audit = self._session.get(WebsiteAudit, audit_id)
        if audit is None:
            return None
        audit.audit_status = "running"
        self._session.commit()
        return audit

    def save_audit_result(
        self,
        audit_id: str,
        result: dict[str, Any],
    ) -> WebsiteAudit | None:
        """Update the queued/running snapshot with completed findings & sync Opportunity Radar."""
        audit = self._session.get(WebsiteAudit, audit_id)
        if audit is None:
            return None

        company = self._session.get(Company, audit.company_id)
        if company is None:
            return None

        for key in (
            "audited_url",
            "final_url",
            "audit_engine",
            "audit_status",
            "is_reachable",
            "http_status",
            "redirect_count",
            "response_time_ms",
            "page_size_bytes",
            "resource_count",
            "has_https",
            "ssl_valid",
            "ssl_expires_at",
            "mobile_friendly",
            "robots_allowed",
            "sitemap_found",
            "overall_health_score",
            "mobile_score",
            "performance_score",
            "seo_score",
            "accessibility_score",
            "best_practices_score",
            "broken_links_count",
            "detected_tech",
            "issues_json",
            "security_json",
            "seo_json",
            "mobile_json",
            "performance_json",
            "recommendations_json",
            "checks_summary_json",
            "duration_ms",
            "error_message",
            "audited_at",
        ):
            if key in result:
                setattr(audit, key, result[key])

        audit.source_url = audit.final_url or audit.audited_url

        # Update company website_status cautiously (respect manual edits!).
        manual = set(company.manually_edited_fields or [])
        if "website_status" not in manual and not company.is_mock:
            if audit.is_reachable is False and audit.audit_status == "failed":
                company.website_status = "broken"
            elif audit.is_reachable is True and audit.http_status and audit.http_status < 400:
                company.website_status = "active"

        # Sync confirmed audit findings into Opportunity Radar WITHOUT duplicating signals.
        if not company.is_mock and audit.audit_status in {"completed", "partial", "failed"}:
            self._sync_radar_signals(company, audit)

        self._session.add(
            AuditLog(
                actor="website_auditor",
                action=f"audit.{audit.audit_status}",
                entity_type="website_audit",
                entity_id=audit.id,
                details_json={
                    "company_id": company.id,
                    "overall_health_score": audit.overall_health_score,
                    "duration_ms": audit.duration_ms,
                },
                is_mock=company.is_mock,
            )
        )
        self._session.commit()
        self._session.refresh(audit)

        # Recalculate Opportunity Radar score cleanly for real audited companies.
        if not company.is_mock:
            RadarRepository(self._session).recalculate_scores(
                company_id=company.id,
                actor="audit_radar_sync",
            )
        return audit

    def _sync_radar_signals(self, company: Company, audit: WebsiteAudit) -> None:
        issues = audit.issues_json if isinstance(audit.issues_json, list) else []
        now = datetime.now(timezone.utc)
        source_url = audit.final_url or audit.audited_url

        for issue in issues:
            if not isinstance(issue, dict) or issue.get("status") != "confirmed_issue":
                continue
            code = str(issue.get("code", ""))
            rule = _AUDIT_SIGNAL_RULES.get(code)
            if rule is None:
                continue

            sig_code, title, base_points, confidence = rule
            existing = self._session.scalar(
                select(OpportunitySignal).where(
                    OpportunitySignal.company_id == company.id,
                    OpportunitySignal.signal_code == sig_code,
                    OpportunitySignal.source_url == source_url,
                )
            )
            evidence = str(issue.get("evidence") or issue.get("title") or title)
            if existing is None:
                self._session.add(
                    OpportunitySignal(
                        company_id=company.id,
                        category="outdated_website",
                        signal_code=sig_code,
                        title=title,
                        evidence_summary=evidence,
                        source_url=source_url,
                        base_points=base_points,
                        confidence=confidence,
                        is_active=True,
                        is_verified=True,
                        is_mock=False,
                        detected_at=now,
                    )
                )
            else:
                existing.evidence_summary = evidence
                existing.detected_at = now
                existing.is_active = True
                existing.is_verified = True

    def _to_summary(self, audit: WebsiteAudit, company: Company) -> dict[str, Any]:
        issues = audit.issues_json if isinstance(audit.issues_json, list) else []
        confirmed = sum(
            1 for i in issues if isinstance(i, dict) and i.get("status") == "confirmed_issue"
        )
        return {
            "id": audit.id,
            "company_id": company.id,
            "company_name": company.legal_name,
            "industry": company.industry,
            "city": company.city,
            "country": company.country,
            "is_mock": audit.is_mock or company.is_mock,
            "audited_url": audit.audited_url,
            "final_url": audit.final_url,
            "audit_engine": audit.audit_engine,
            "audit_status": audit.audit_status,
            "is_reachable": audit.is_reachable,
            "http_status": audit.http_status,
            "redirect_count": audit.redirect_count,
            "response_time_ms": audit.response_time_ms,
            "has_https": audit.has_https,
            "ssl_valid": audit.ssl_valid,
            "mobile_friendly": audit.mobile_friendly,
            "overall_health_score": audit.overall_health_score,
            "performance_score": audit.performance_score,
            "seo_score": audit.seo_score,
            "mobile_score": audit.mobile_score,
            "accessibility_score": audit.accessibility_score,
            "best_practices_score": audit.best_practices_score,
            "broken_links_count": audit.broken_links_count,
            "issues_count": len(issues),
            "confirmed_issues_count": confirmed,
            "duration_ms": audit.duration_ms,
            "error_message": audit.error_message,
            "has_report": bool(audit.report_path and Path(audit.report_path).exists()),
            "audited_at": audit.audited_at,
        }

    def list_audits(
        self,
        *,
        filter_category: str = "all",
        search: str | None = None,
        data_type: str = "all",
        limit: int = 100,
    ) -> dict[str, Any]:
        stmt = (
            select(WebsiteAudit, Company)
            .join(Company, WebsiteAudit.company_id == Company.id)
            .order_by(WebsiteAudit.audited_at.desc())
        )
        rows = list(self._session.execute(stmt).all())

        # Optional REAL vs MOCK separation
        if data_type == "real":
            rows = [(a, c) for a, c in rows if not (a.is_mock or c.is_mock)]
        elif data_type == "mock":
            rows = [(a, c) for a, c in rows if (a.is_mock or c.is_mock)]

        summaries = [self._to_summary(a, c) for a, c in rows]

        def _classify(item: dict[str, Any]) -> str:
            st = item["audit_status"]
            score = item["overall_health_score"]
            if st in {"queued", "running", "failed", "blocked"} or score is None:
                return "not_completed"
            if score < 55 or item["has_https"] is False or item["ssl_valid"] is False:
                return "critical"
            if score < 80:
                return "needs_improvement"
            return "healthy"

        stats = {
            "total": len(summaries),
            "healthy": sum(1 for s in summaries if _classify(s) == "healthy"),
            "needs_improvement": sum(1 for s in summaries if _classify(s) == "needs_improvement"),
            "critical": sum(1 for s in summaries if _classify(s) == "critical"),
            "not_completed": sum(1 for s in summaries if _classify(s) == "not_completed"),
        }

        filtered = summaries
        if filter_category != "all":
            filtered = [s for s in filtered if _classify(s) == filter_category]
        if search and search.strip():
            q = search.strip().lower()
            filtered = [
                s
                for s in filtered
                if q in s["company_name"].lower()
                or q in s["audited_url"].lower()
                or q in (s["industry"] or "").lower()
            ]

        return {
            "items": filtered[:limit],
            "total": len(filtered),
            "stats": stats,
        }

    def get_detail(self, audit_id: str) -> dict[str, Any] | None:
        audit = self._session.get(WebsiteAudit, audit_id)
        if audit is None:
            return None
        company = self._session.get(Company, audit.company_id)
        if company is None:
            return None

        summary = self._to_summary(audit, company)
        latest_score = self._session.scalar(
            select(OpportunityScore)
            .where(OpportunityScore.company_id == company.id)
            .order_by(OpportunityScore.calculated_at.desc())
        )
        audit_signals = list(
            self._session.scalars(
                select(OpportunitySignal).where(
                    OpportunitySignal.company_id == company.id,
                    OpportunitySignal.category == "outdated_website",
                    OpportunitySignal.signal_code.like("audit_%"),
                )
            ).all()
        )
        return {
            **summary,
            "page_size_bytes": audit.page_size_bytes,
            "resource_count": audit.resource_count,
            "ssl_expires_at": audit.ssl_expires_at,
            "robots_allowed": audit.robots_allowed,
            "sitemap_found": audit.sitemap_found,
            "detected_tech": audit.detected_tech,
            "issues_json": audit.issues_json,
            "security_json": audit.security_json,
            "seo_json": audit.seo_json,
            "mobile_json": audit.mobile_json,
            "performance_json": audit.performance_json,
            "recommendations_json": audit.recommendations_json,
            "checks_summary_json": audit.checks_summary_json,
            "radar_signals_created": [
                {
                    "signal_code": s.signal_code,
                    "title": s.title,
                    "base_points": s.base_points,
                    "confidence": s.confidence,
                    "evidence_summary": s.evidence_summary,
                }
                for s in audit_signals
            ],
            "radar_score": latest_score.total_score if latest_score else None,
            "radar_tier": latest_score.priority_tier if latest_score else None,
        }

    def get_company_history(self, company_id: str) -> dict[str, Any] | None:
        company = self._session.get(Company, company_id)
        if company is None:
            return None
        audits = list(
            self._session.scalars(
                select(WebsiteAudit)
                .where(WebsiteAudit.company_id == company.id)
                .order_by(WebsiteAudit.audited_at.desc())
            ).all()
        )
        return {
            "company_id": company.id,
            "company_name": company.legal_name,
            "audits": [self._to_summary(a, company) for a in audits],
        }

    def ensure_pdf_report(self, audit_id: str, *, output_dir: Path | None = None) -> Path | None:
        audit = self._session.get(WebsiteAudit, audit_id)
        if audit is None:
            return None
        company = self._session.get(Company, audit.company_id)
        if company is None:
            return None

        allowed_root = (output_dir or AUDIT_REPORTS_DIR).resolve()
        if audit.report_path:
            candidate = Path(audit.report_path).resolve()
            try:
                candidate.relative_to(allowed_root)
            except ValueError:
                candidate = None  # Ignore out-of-directory paths safely.
            if candidate is not None and candidate.exists():
                return candidate

        audit_dict = {
            "id": audit.id,
            "audited_url": audit.audited_url,
            "audited_at": audit.audited_at.isoformat(),
            "audit_status": audit.audit_status,
            "audit_engine": audit.audit_engine,
            "overall_health_score": audit.overall_health_score,
            "performance_score": audit.performance_score,
            "seo_score": audit.seo_score,
            "mobile_score": audit.mobile_score,
            "is_reachable": audit.is_reachable,
            "http_status": audit.http_status,
            "redirect_count": audit.redirect_count,
            "response_time_ms": audit.response_time_ms,
            "page_size_bytes": audit.page_size_bytes,
            "broken_links_count": audit.broken_links_count,
            "has_https": audit.has_https,
            "ssl_valid": audit.ssl_valid,
            "mobile_friendly": audit.mobile_friendly,
            "duration_ms": audit.duration_ms,
            "issues_json": audit.issues_json,
            "checks_summary_json": audit.checks_summary_json,
        }
        company_dict = {
            "legal_name": company.legal_name,
            "industry": company.industry,
            "city": company.city,
            "country": company.country,
            "is_mock": company.is_mock,
        }
        pdf_path = generate_audit_pdf(audit_dict, company_dict, output_dir=output_dir)
        audit.report_path = str(pdf_path)
        self._session.commit()
        return pdf_path
