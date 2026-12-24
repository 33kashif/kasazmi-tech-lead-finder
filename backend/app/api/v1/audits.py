"""REST API endpoints for Phase 5 SSRF-safe website auditing & downloadable PDF reports."""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.ssrf_guard import UnsafeUrlError, validate_public_url
from app.db.models import Company, WebsiteAudit
from app.db.repositories.audit_repo import AuditRepository, DuplicateActiveAuditError
from app.db.session import get_db, get_session_factory
from app.schemas.audit import (
    AuditDetailResponse,
    AuditFilterCategory,
    AuditHistoryResponse,
    AuditListResponse,
    AuditStatusResponse,
    AuditSummaryItem,
    StartAuditRequest,
)
from app.services.auditing.engine import run_website_audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/audits", tags=["website-auditing"])


def execute_audit_background(audit_id: str, target_url: str, session_factory=None) -> None:
    """Run an audit asynchronously using its own DB session so API requests stay non-blocking."""
    factory = session_factory or get_session_factory()
    with factory() as session:
        repo = AuditRepository(session)
        repo.mark_running(audit_id)
        try:
            result = run_website_audit(target_url)
            repo.save_audit_result(audit_id, result)
        except Exception as exc:
            logger.exception("Background website audit %s failed unexpectedly: %s", audit_id, exc)
            repo.save_audit_result(
                audit_id,
                {
                    "audit_status": "failed",
                    "error_message": "Unexpected internal error during audit execution.",
                },
            )


@router.post(
    "",
    response_model=AuditStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a background SSRF-safe website audit",
)
def start_website_audit(
    payload: StartAuditRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> AuditStatusResponse:
    company = db.get(Company, payload.company_id)
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )

    raw_url = (payload.website_url or company.website_url or "").strip()
    if not raw_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No website URL provided and this company has no website URL stored.",
        )

    # Pre-validate scheme/host/IP immediately so unsafe URLs return 400 before queuing.
    try:
        validated = validate_public_url(raw_url)
    except UnsafeUrlError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    repo = AuditRepository(db)
    try:
        audit = repo.create_queued_audit(company, validated.url)
    except DuplicateActiveAuditError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    background_tasks.add_task(execute_audit_background, audit.id, validated.url)
    return AuditStatusResponse(
        id=audit.id,
        company_id=audit.company_id,
        audited_url=audit.audited_url,
        audit_status=audit.audit_status,  # type: ignore[arg-type]
        overall_health_score=audit.overall_health_score,
        duration_ms=audit.duration_ms,
        error_message=audit.error_message,
        audited_at=audit.audited_at,
    )


@router.get(
    "",
    response_model=AuditListResponse,
    summary="List website audits with health filters and stats",
)
def list_audits(
    filter: AuditFilterCategory = Query(default="all"),
    search: str | None = Query(default=None, max_length=200),
    data_type: str = Query(default="all", pattern="^(all|real|mock)$"),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
) -> AuditListResponse:
    repo = AuditRepository(db)
    data = repo.list_audits(
        filter_category=filter,
        search=search,
        data_type=data_type,
        limit=limit,
    )
    return AuditListResponse(
        items=[AuditSummaryItem(**item) for item in data["items"]],
        total=data["total"],
        stats=data["stats"],
    )


@router.get(
    "/{audit_id}/status",
    response_model=AuditStatusResponse,
    summary="Check progress/status of a website audit",
)
def get_audit_status(
    audit_id: str,
    db: Session = Depends(get_db),
) -> AuditStatusResponse:
    audit = db.get(WebsiteAudit, audit_id)
    if audit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit not found.")
    return AuditStatusResponse(
        id=audit.id,
        company_id=audit.company_id,
        audited_url=audit.audited_url,
        audit_status=audit.audit_status,  # type: ignore[arg-type]
        overall_health_score=audit.overall_health_score,
        duration_ms=audit.duration_ms,
        error_message=audit.error_message,
        audited_at=audit.audited_at,
    )


@router.get(
    "/{audit_id}",
    response_model=AuditDetailResponse,
    summary="Retrieve full website audit findings, evidence, and Radar impact",
)
def get_audit_detail(
    audit_id: str,
    db: Session = Depends(get_db),
) -> AuditDetailResponse:
    repo = AuditRepository(db)
    detail = repo.get_detail(audit_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit not found.")
    return AuditDetailResponse(**detail)


@router.get(
    "/company/{company_id}/history",
    response_model=AuditHistoryResponse,
    summary="Retrieve historical audits for a specific company",
)
def get_company_audit_history(
    company_id: str,
    db: Session = Depends(get_db),
) -> AuditHistoryResponse:
    repo = AuditRepository(db)
    history = repo.get_company_history(company_id)
    if history is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    return AuditHistoryResponse(**history)


@router.get(
    "/{audit_id}/report",
    summary="Generate and download the corporate PDF audit report",
)
def download_audit_report(
    audit_id: str,
    db: Session = Depends(get_db),
) -> FileResponse:
    repo = AuditRepository(db)
    pdf_path = repo.ensure_pdf_report(audit_id)
    if pdf_path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit not found.")
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=f"kasazmi-website-audit-{audit_id[:8]}.pdf",
    )
