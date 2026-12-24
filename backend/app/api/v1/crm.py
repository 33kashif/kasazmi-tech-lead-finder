"""FastAPI REST endpoints for Phase 8 CRM & Smart Outreach Management."""

from __future__ import annotations

import csv
import io
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import FollowUpTask
from app.db.repositories.crm_repo import (
    CrmDuplicateError,
    CrmRepository,
    CrmValidationError,
)
from app.db.session import get_db
from app.schemas.crm import (
    CrmDashboardResponse,
    CrmLeadDetailResponse,
    CrmLeadListResponse,
    CrmLeadResponse,
    CrmStage,
    DraftGenerateRequest,
    DraftMarkSentRequest,
    DraftPreviewResponse,
    DraftSaveRequest,
    DraftUpdateRequest,
    FollowUpCreateRequest,
    FollowUpTaskResponse,
    FollowUpUpdateRequest,
    ImportableCompaniesResponse,
    ImportLeadsRequest,
    ImportLeadsResponse,
    LeadCreateRequest,
    LeadNoteCreateRequest,
    LeadNoteResponse,
    LeadPriority,
    LeadSortBy,
    LeadStatusChangeRequest,
    LeadUpdateRequest,
    OutreachDraftResponse,
    TemplateOption,
    TemplatesCatalogResponse,
)
from app.services.outreach.exporter import render_draft_as_eml, render_draft_as_txt
from app.services.outreach.templates import TEMPLATE_CATALOG

router = APIRouter(prefix="/crm", tags=["crm-outreach"])


def _get_repo(db: Session = Depends(get_db)) -> CrmRepository:
    return CrmRepository(db)


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")
    return cleaned[:60] or "outreach_draft"


@router.get("/dashboard", response_model=CrmDashboardResponse, summary="Get live CRM KPIs and chart data")
def get_crm_dashboard(
    data_type: Literal["all", "real", "mock"] = Query(default="all"),
    repo: CrmRepository = Depends(_get_repo),
) -> CrmDashboardResponse:
    return CrmDashboardResponse.model_validate(repo.get_dashboard(data_type=data_type))


@router.get(
    "/templates",
    response_model=TemplatesCatalogResponse,
    summary="List outreach draft templates and Ollama Phase 9 hook status",
)
def get_outreach_templates() -> TemplatesCatalogResponse:
    settings = get_settings()
    return TemplatesCatalogResponse(
        templates=[
            TemplateOption(
                key=t.key,
                label=t.label,
                description=t.description,
                recommended_for=t.recommended_for,
            )
            for t in TEMPLATE_CATALOG
        ],
        ollama_available=bool(settings.ollama_enabled),
        ollama_notice=(
            "Optional local Ollama AI drafting will plug into OutreachDraftProvider in Phase 9. "
            "No API key or paid AI subscription is required."
        ),
        safety_notice=(
            "Local drafts only. Emails are NEVER sent automatically — explicit permission and human action are always required."
        ),
    )


@router.get(
    "/importable-companies",
    response_model=ImportableCompaniesResponse,
    summary="List Radar / discovered companies not yet imported into CRM",
)
def list_importable_companies(
    data_type: Literal["all", "real", "mock"] = Query(default="all"),
    search: str | None = Query(default=None, max_length=200),
    repo: CrmRepository = Depends(_get_repo),
) -> ImportableCompaniesResponse:
    return ImportableCompaniesResponse.model_validate(
        repo.list_importable_companies(data_type=data_type, search=search)
    )


@router.post("/leads", response_model=CrmLeadResponse, status_code=status.HTTP_201_CREATED, summary="Create a manual CRM lead")
def create_lead(
    payload: LeadCreateRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> CrmLeadResponse:
    try:
        lead = repo.create_manual_lead(payload.model_dump())
    except CrmDuplicateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return CrmLeadResponse.model_validate(lead)


@router.post("/leads/import", response_model=ImportLeadsResponse, summary="Import companies from Opportunity Radar or Discovery")
def import_leads(
    payload: ImportLeadsRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> ImportLeadsResponse:
    res = repo.import_companies(
        payload.company_ids,
        lead_source=payload.lead_source,
        default_status=payload.default_status,
        default_priority=payload.default_priority,
    )
    return ImportLeadsResponse.model_validate(res)


@router.get("/leads", response_model=CrmLeadListResponse, summary="List, search, and filter CRM leads")
def list_leads(
    search: str | None = Query(default=None, max_length=200),
    lead_status: CrmStage | None = Query(default=None, alias="status"),
    priority: LeadPriority | None = Query(default=None),
    country: str | None = Query(default=None, max_length=100),
    city: str | None = Query(default=None, max_length=120),
    industry: str | None = Query(default=None, max_length=120),
    tag: str | None = Query(default=None, max_length=60),
    follow_up: Literal["overdue", "upcoming", "none"] | None = Query(default=None),
    include_archived: bool = Query(default=False),
    data_type: Literal["all", "real", "mock"] = Query(default="all"),
    sort_by: LeadSortBy = Query(default="updated_desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    repo: CrmRepository = Depends(_get_repo),
) -> CrmLeadListResponse:
    data = repo.list_leads(
        search=search,
        status=lead_status,
        priority=priority,
        country=country,
        city=city,
        industry=industry,
        tag=tag,
        follow_up=follow_up,
        include_archived=include_archived,
        data_type=data_type,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )
    return CrmLeadListResponse.model_validate(data)


def _csv_safe(value: object) -> str:
    """Prevent CSV formula injection in Excel/Sheets (prefix leading =, +, -, @)."""
    text = str(value if value is not None else "")
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@router.get("/leads/export", summary="Export CRM leads safely as CSV (formula-injection protected)")
def export_leads_csv(
    data_type: Literal["all", "real", "mock"] = Query(default="real"),
    include_archived: bool = Query(default=False),
    repo: CrmRepository = Depends(_get_repo),
) -> Response:
    data = repo.list_leads(
        include_archived=include_archived,
        data_type=data_type,
        limit=1000,
        offset=0,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Company Name",
            "Data Status",
            "Industry",
            "City",
            "Country",
            "Website",
            "Business Email",
            "Business Phone",
            "Contact Source",
            "Opportunity Score",
            "Stage",
            "Priority",
            "Tags",
            "Notes",
            "Last Contacted",
            "Next Follow-up",
            "Created At",
        ]
    )
    for item in data["items"]:
        writer.writerow(
            [
                _csv_safe(item["company_name"]),
                "MOCK" if item["is_mock"] else "REAL",
                _csv_safe(item["industry"]),
                _csv_safe(item["city"]),
                _csv_safe(item["country"]),
                _csv_safe(item["website_url"] or "No official website found in checked sources."),
                _csv_safe(item["business_email"] or "Not found"),
                _csv_safe(item["business_phone"] or "Not found"),
                _csv_safe(item["contact_source"] or "Not found"),
                item["opportunity_score"] if item["opportunity_score"] is not None else "",
                _csv_safe(item["status"]),
                _csv_safe(item["priority"]),
                _csv_safe(", ".join(item["tags"] or [])),
                _csv_safe(item["notes"]),
                item["last_contacted_at"].isoformat() if item["last_contacted_at"] else "",
                item["next_follow_up_at"].isoformat() if item["next_follow_up_at"] else "",
                item["created_at"].isoformat() if item["created_at"] else "",
            ]
        )
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="kasazmi-crm-leads.csv"'},
    )


@router.get("/leads/{lead_id}", response_model=CrmLeadDetailResponse, summary="Get complete CRM lead profile & timeline")
def get_lead_detail(
    lead_id: str,
    repo: CrmRepository = Depends(_get_repo),
) -> CrmLeadDetailResponse:
    lead = repo.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CRM lead not found.")
    return CrmLeadDetailResponse.model_validate(repo.get_lead_detail(lead), from_attributes=True)


@router.patch("/leads/{lead_id}", response_model=CrmLeadResponse, summary="Update CRM lead details, priority, tags, or archive state")
def update_lead(
    lead_id: str,
    payload: LeadUpdateRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> CrmLeadResponse:
    lead = repo.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CRM lead not found.")
    updated = repo.update_lead(lead, payload.model_dump(exclude_unset=True))
    return CrmLeadResponse.model_validate(updated)


@router.patch("/leads/{lead_id}/status", response_model=CrmLeadResponse, summary="Move CRM lead across the 10-stage sales pipeline")
def change_lead_status(
    lead_id: str,
    payload: LeadStatusChangeRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> CrmLeadResponse:
    lead = repo.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CRM lead not found.")
    updated = repo.change_status(
        lead,
        payload.status,
        note=payload.note,
        lost_reason=payload.lost_reason,
    )
    return CrmLeadResponse.model_validate(updated)


@router.delete("/leads/{lead_id}", summary="Safely archive (default) or permanently delete a CRM lead")
def delete_or_archive_lead(
    lead_id: str,
    permanent: bool = Query(default=False),
    repo: CrmRepository = Depends(_get_repo),
) -> dict[str, str]:
    lead = repo.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CRM lead not found.")
    msg = repo.archive_or_delete(lead, permanent=permanent)
    return {"message": msg}


@router.post("/leads/{lead_id}/notes", response_model=LeadNoteResponse, status_code=status.HTTP_201_CREATED, summary="Add a timestamped note to a lead")
def add_lead_note(
    lead_id: str,
    payload: LeadNoteCreateRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> LeadNoteResponse:
    lead = repo.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CRM lead not found.")
    note = repo.add_note(lead, payload.content)
    return LeadNoteResponse.model_validate(note, from_attributes=True)


# --- Follow-ups ---

@router.get("/follow-ups", summary="List overdue and upcoming follow-up tasks")
def list_follow_ups(
    data_type: Literal["all", "real", "mock"] = Query(default="all"),
    task_status: Literal["pending", "completed", "cancelled"] | None = Query(default="pending", alias="status"),
    repo: CrmRepository = Depends(_get_repo),
) -> dict[str, list[FollowUpTaskResponse]]:
    res = repo.list_follow_ups(data_type=data_type, status=task_status)
    return {
        "overdue": [FollowUpTaskResponse.model_validate(x) for x in res["overdue"]],
        "upcoming": [FollowUpTaskResponse.model_validate(x) for x in res["upcoming"]],
        "all": [FollowUpTaskResponse.model_validate(x) for x in res["all"]],
    }


@router.post("/leads/{lead_id}/follow-ups", response_model=FollowUpTaskResponse, status_code=status.HTTP_201_CREATED, summary="Schedule a follow-up task")
def schedule_follow_up(
    lead_id: str,
    payload: FollowUpCreateRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> FollowUpTaskResponse:
    lead = repo.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CRM lead not found.")
    task = repo.schedule_follow_up(lead, title=payload.title, due_at=payload.due_at, notes=payload.notes)
    return FollowUpTaskResponse.model_validate(task)


@router.patch("/follow-ups/{task_id}", response_model=FollowUpTaskResponse, summary="Update or complete a follow-up task")
def update_follow_up(
    task_id: str,
    payload: FollowUpUpdateRequest,
    db: Session = Depends(get_db),
    repo: CrmRepository = Depends(_get_repo),
) -> FollowUpTaskResponse:
    task = db.get(FollowUpTask, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up task not found.")
    updated = repo.update_follow_up(
        task,
        title=payload.title,
        due_at=payload.due_at,
        status=payload.status,
        notes=payload.notes,
    )
    return FollowUpTaskResponse.model_validate(updated)


# --- Outreach Drafts ---

@router.post("/leads/{lead_id}/drafts/generate", response_model=DraftPreviewResponse, summary="Generate evidence-grounded local email draft preview")
def generate_draft(
    lead_id: str,
    payload: DraftGenerateRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> DraftPreviewResponse:
    lead = repo.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CRM lead not found.")
    res = repo.generate_draft(
        lead,
        template_key=payload.template_key,
        custom_note=payload.custom_note,
        recipient_address=payload.recipient_address,
        save=payload.save,
    )
    return DraftPreviewResponse.model_validate(res, from_attributes=True)


@router.get("/leads/{lead_id}/drafts", response_model=list[OutreachDraftResponse], summary="List all saved draft versions for a lead")
def list_drafts(
    lead_id: str,
    repo: CrmRepository = Depends(_get_repo),
) -> list[OutreachDraftResponse]:
    lead = repo.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CRM lead not found.")
    drafts = repo.list_drafts(lead.id)
    return [OutreachDraftResponse.model_validate(d, from_attributes=True) for d in drafts]


@router.post("/leads/{lead_id}/drafts", response_model=OutreachDraftResponse, status_code=status.HTTP_201_CREATED, summary="Save a new versioned outreach draft")
def save_draft(
    lead_id: str,
    payload: DraftSaveRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> OutreachDraftResponse:
    lead = repo.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CRM lead not found.")
    draft = repo.save_draft(
        lead,
        template_key=payload.template_key,
        recipient_address=payload.recipient_address,
        subject=payload.subject,
        body=payload.body,
        generator_type=payload.generator_type,
        personalization_facts=payload.personalization_facts,
    )
    return OutreachDraftResponse.model_validate(draft, from_attributes=True)


@router.patch("/drafts/{draft_id}", response_model=OutreachDraftResponse, summary="Edit draft or update human approval status")
def update_draft(
    draft_id: str,
    payload: DraftUpdateRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> OutreachDraftResponse:
    draft = repo.get_draft(draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach draft not found.")
    try:
        updated = repo.update_draft(
            draft,
            recipient_address=payload.recipient_address,
            subject=payload.subject,
            body=payload.body,
            approval_status=payload.approval_status,
            consent_verified=payload.consent_verified,
            suppress_reason=payload.suppress_reason,
        )
    except CrmValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return OutreachDraftResponse.model_validate(updated, from_attributes=True)


@router.post("/drafts/{draft_id}/mark-sent", response_model=OutreachDraftResponse, summary="Record that a draft was sent manually outside this app")
def mark_draft_sent(
    draft_id: str,
    payload: DraftMarkSentRequest,
    repo: CrmRepository = Depends(_get_repo),
) -> OutreachDraftResponse:
    draft = repo.get_draft(draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach draft not found.")
    try:
        updated = repo.mark_draft_manually_sent(
            draft,
            confirm_manually_sent=payload.confirm_manually_sent,
            sent_note=payload.sent_note,
            advance_status_to=payload.advance_status_to,
        )
    except CrmValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return OutreachDraftResponse.model_validate(updated, from_attributes=True)


@router.get("/drafts/{draft_id}/export", summary="Export outreach draft as .txt or .eml (X-Unsent: 1)")
def export_draft(
    draft_id: str,
    export_format: Literal["txt", "eml"] = Query(default="txt", alias="format"),
    repo: CrmRepository = Depends(_get_repo),
) -> Response:
    draft = repo.get_draft(draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach draft not found.")
    lead = repo.get_lead(draft.crm_lead_id) if draft.crm_lead_id else None
    comp_name = lead.company_name if lead else "Lead"
    fname = f"{_safe_filename(comp_name)}_v{draft.version_number}.{export_format}"

    if export_format == "eml":
        content = render_draft_as_eml(
            recipient_address=draft.recipient_address,
            subject=draft.subject,
            body=draft.body,
        )
        return Response(
            content=content,
            media_type="message/rfc822",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    txt = render_draft_as_txt(
        company_name=comp_name,
        recipient_address=draft.recipient_address,
        subject=draft.subject,
        body=draft.body,
        version_number=draft.version_number,
        approval_status=draft.approval_status,
    )
    return Response(
        content=txt.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
