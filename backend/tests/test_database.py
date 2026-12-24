"""Tests verifying Alembic migrations, table schema, relationships, and DB constraints."""

from datetime import date
from pathlib import Path

from alembic import command
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.init_db import build_alembic_config
from app.db.models import (
    AuditLog,
    Company,
    CompanySource,
    OpportunityScore,
    OpportunitySignal,
    OutreachDraft,
    ScanJob,
    WebsiteAudit,
)

EXPECTED_TABLES = {
    "companies",
    "company_sources",
    "website_audits",
    "opportunity_signals",
    "opportunity_scores",
    "outreach_drafts",
    "scan_jobs",
    "audit_logs",
}


def test_all_required_tables_created_by_alembic(test_engine) -> None:
    inspector = inspect(test_engine)
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)
    assert "alembic_version" in tables


def test_alembic_downgrade_and_reupgrade_cleanly(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'migration_roundtrip.db').as_posix()}"
    cfg = build_alembic_config(db_url)

    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_sqlite_foreign_keys_pragma_is_enabled(db_session: Session) -> None:
    fk_setting = db_session.execute(text("PRAGMA foreign_keys")).scalar()
    assert fk_setting == 1


def test_foreign_key_violation_rejected(db_session: Session) -> None:
    orphan_source = CompanySource(
        company_id="00000000-0000-0000-0000-000000000000",
        source_type="mock",
        source_name="Synthetic Test",
        source_url="https://example.com/mock-source",
        is_mock=True,
    )
    db_session.add(orphan_source)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_full_relationships_and_cascade_rules(db_session: Session) -> None:
    scan_job = ScanJob(
        scan_type="mock_seed",
        query_params={"city": "Demo City"},
        data_mode="mock",
        status="completed",
        items_fetched=1,
        companies_created=1,
        signals_created=1,
    )
    company = Company(
        legal_name="Example Mock Clinic",
        normalized_name="example mock clinic",
        industry="Healthcare",
        country="India",
        city="Pune",
        website_url="https://example.com",
        website_domain="example.com",
        website_status="active",
        incorporated_date=date(2026, 10, 1),
        is_mock=True,
    )
    db_session.add_all([scan_job, company])
    db_session.flush()

    source = CompanySource(
        company_id=company.id,
        scan_job_id=scan_job.id,
        source_type="mock",
        source_name="Synthetic Seed",
        source_url="https://example.com/company/demo",
        attribution_text="Mock test record (not a real business)",
        is_mock=True,
    )
    audit = WebsiteAudit(
        company_id=company.id,
        audited_url="https://example.com",
        audit_engine="mock",
        is_reachable=True,
        http_status=200,
        has_https=True,
        ssl_valid=True,
        mobile_friendly=False,
        performance_score=42,
        seo_score=60,
        accessibility_score=70,
        best_practices_score=65,
        broken_links_count=2,
        detected_tech=["legacy-template"],
        issues_json=[{"code": "slow_lcp", "severity": "high"}],
        source_url="https://example.com",
        is_mock=True,
    )
    signal = OpportunitySignal(
        company_id=company.id,
        category="outdated_website",
        signal_code="low_performance_score",
        title="Mock low performance signal",
        evidence_summary="Performance score 42/100 in synthetic test audit.",
        source_url="https://example.com",
        base_points=20.0,
        confidence=0.9,
        is_mock=True,
    )
    score = OpportunityScore(
        company_id=company.id,
        total_score=68,
        priority_tier="warm",
        category_breakdown={"outdated_website": 18.0},
        analysis_engine="deterministic-rules",
        summary_text="Mock summary for DB relationship test.",
        recommended_service="Website redesign",
        is_mock=True,
    )
    draft = OutreachDraft(
        company_id=company.id,
        channel="email",
        recipient_address="contact@example.com",
        source_url="https://example.com/contact",
        subject="Demo draft subject",
        body="Demo draft body awaiting human approval.",
        generator_type="template",
        approval_status="draft",
        consent_verified=False,
        is_mock=True,
    )
    log = AuditLog(
        actor="pytest",
        action="test.seed",
        entity_type="company",
        entity_id=company.id,
        details_json={"note": "relationship test"},
        is_mock=True,
    )
    db_session.add_all([source, audit, signal, score, draft, log])
    db_session.commit()

    # Reload via ORM relationships
    reloaded = db_session.get(Company, company.id)
    assert reloaded is not None
    assert len(reloaded.sources) == 1
    assert reloaded.sources[0].scan_job is not None
    assert len(reloaded.website_audits) == 1
    assert len(reloaded.opportunity_signals) == 1
    assert len(reloaded.opportunity_scores) == 1
    assert len(reloaded.outreach_drafts) == 1

    # Capture IDs before deleting so post-delete checks do not touch expired ORM instances.
    company_id = company.id
    source_id = source.id
    audit_id = audit.id
    signal_id = signal.id
    score_id = score.id
    draft_id = draft.id

    # Deleting ScanJob preserves CompanySource with scan_job_id set to NULL.
    db_session.delete(scan_job)
    db_session.commit()
    db_session.expire_all()
    assert db_session.get(CompanySource, source_id).scan_job_id is None

    # Deleting Company cascades to all child records cleanly.
    db_session.delete(db_session.get(Company, company_id))
    db_session.commit()
    db_session.expire_all()
    assert db_session.get(CompanySource, source_id) is None
    assert db_session.get(WebsiteAudit, audit_id) is None
    assert db_session.get(OpportunitySignal, signal_id) is None
    assert db_session.get(OpportunityScore, score_id) is None
    assert db_session.get(OutreachDraft, draft_id) is None


def test_outreach_draft_cannot_be_approved_without_consent(db_session: Session) -> None:
    company = Company(
        legal_name="Consent Check Co",
        normalized_name="consent check co",
        country="India",
        city="Mumbai",
        is_mock=True,
    )
    db_session.add(company)
    db_session.flush()

    bad_draft = OutreachDraft(
        company_id=company.id,
        subject="Unconsented approval attempt",
        body="Should be blocked by DB CheckConstraint.",
        approval_status="approved",
        consent_verified=False,
        is_mock=True,
    )
    db_session.add(bad_draft)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_score_range_constraint_rejects_out_of_bounds_values(db_session: Session) -> None:
    company = Company(
        legal_name="Bounds Test Co",
        normalized_name="bounds test co",
        country="India",
        city="Delhi",
        is_mock=True,
    )
    db_session.add(company)
    db_session.flush()

    bad_score = OpportunityScore(
        company_id=company.id,
        total_score=150,
        priority_tier="hot",
        category_breakdown={},
        is_mock=True,
    )
    db_session.add(bad_score)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
