"""FastAPI endpoints for Phase 7 Public Business Contact Intelligence."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.repositories.contacts_repo import (
    ContactConflictError,
    ContactValidationError,
    ContactsRepository,
)
from app.db.session import get_db
from app.schemas.contacts import (
    BusinessContactResponse,
    CompanyContactProfileResponse,
    CompanyCrmPrepUpdateRequest,
    ContactDirectoryResponse,
    ContactHistoryResponse,
    ContactSortBy,
    ContactUpdateRequest,
    EnrichContactsRequest,
    EnrichContactsResponse,
    ManualContactCreateRequest,
    VerificationStatus,
)
from app.services.contacts.enrichment import enrich_company_public_contacts

router = APIRouter(prefix="/contacts", tags=["contact-intelligence"])


def _get_repo(db: Session = Depends(get_db)) -> ContactsRepository:
    return ContactsRepository(db)


@router.get("", response_model=ContactDirectoryResponse, summary="Search and filter company contact directory")
def list_contacts_directory(
    search: str | None = Query(default=None, max_length=200),
    country: str | None = Query(default=None, max_length=100),
    city: str | None = Query(default=None, max_length=120),
    industry: str | None = Query(default=None, max_length=120),
    email_available: bool | None = Query(default=None),
    phone_available: bool | None = Query(default=None),
    website_available: bool | None = Query(default=None),
    verification_status: VerificationStatus | None = Query(default=None),
    data_type: Literal["real", "mock", "all"] = Query(default="all"),
    sort_by: ContactSortBy = Query(default="company_name"),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    repo: ContactsRepository = Depends(_get_repo),
) -> ContactDirectoryResponse:
    data = repo.list_directory(
        search=search,
        country=country,
        city=city,
        industry=industry,
        email_available=email_available,
        phone_available=phone_available,
        website_available=website_available,
        verification_status=verification_status,
        data_type=data_type,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )
    return ContactDirectoryResponse.model_validate(data)


@router.get(
    "/companies/{company_id}",
    response_model=CompanyContactProfileResponse,
    summary="Retrieve full public contact profile for a company",
)
def get_company_contact_profile(
    company_id: str,
    repo: ContactsRepository = Depends(_get_repo),
) -> CompanyContactProfileResponse:
    company = repo.get_company(company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    profile = repo.get_company_profile(company)
    return CompanyContactProfileResponse.model_validate(profile, from_attributes=True)


@router.post(
    "/companies/{company_id}/enrich",
    response_model=EnrichContactsResponse,
    summary="Find Public Contacts from OSM provenance and permitted official pages",
)
def enrich_company_contacts(
    company_id: str,
    payload: EnrichContactsRequest = EnrichContactsRequest(),
    db: Session = Depends(get_db),
    repo: ContactsRepository = Depends(_get_repo),
) -> EnrichContactsResponse:
    company = repo.get_company(company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")

    enrichment = enrich_company_public_contacts(
        db,
        company,
        use_cache=payload.use_cache,
    )
    counts = repo.upsert_enrichment_result(company, enrichment)
    return EnrichContactsResponse(
        company_id=company.id,
        company_name=company.legal_name,
        osm_contacts_checked=enrichment.osm_contacts_checked,
        contacts_created=counts["created"],
        contacts_updated=counts["updated"],
        contacts_skipped_manual=counts["skipped_manual"],
        duplicates_merged=counts["duplicates_merged"],
        pages_visited=enrichment.pages_visited,
        pages_from_cache=enrichment.pages_from_cache,
        robots_blocked_urls=enrichment.robots_blocked_urls,
        warnings=enrichment.warnings,
        skipped_reason=enrichment.skipped_reason,
        total_contacts_now=counts["total_now"],
    )


@router.post(
    "/companies/{company_id}",
    response_model=BusinessContactResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Manually add a verified public business contact",
)
def add_manual_contact(
    company_id: str,
    payload: ManualContactCreateRequest,
    repo: ContactsRepository = Depends(_get_repo),
) -> BusinessContactResponse:
    company = repo.get_company(company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    try:
        contact = repo.create_manual_contact(
            company,
            contact_type=payload.contact_type,
            contact_value=payload.contact_value,
            source_url=payload.source_url,
            source_type=payload.source_type,
            platform_label=payload.platform_label,
            verification_status=payload.verification_status,
            confidence_level=payload.confidence_level,
            is_preferred=payload.is_preferred,
            notes=payload.notes,
            evidence_excerpt=payload.evidence_excerpt,
        )
    except ContactValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except ContactConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return BusinessContactResponse.model_validate(contact, from_attributes=True)


@router.patch(
    "/companies/{company_id}/crm-prep",
    response_model=CompanyContactProfileResponse,
    summary="Update preferred contact channel, contacted status, and CRM prep notes",
)
def update_company_crm_prep(
    company_id: str,
    payload: CompanyCrmPrepUpdateRequest,
    repo: ContactsRepository = Depends(_get_repo),
) -> CompanyContactProfileResponse:
    company = repo.get_company(company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    repo.update_company_crm_prep(
        company,
        preferred_contact_channel=payload.preferred_contact_channel,
        contacted=payload.contacted,
        saved_to_crm=payload.saved_to_crm,
        notes=payload.notes,
    )
    return CompanyContactProfileResponse.model_validate(
        repo.get_company_profile(company),
        from_attributes=True,
    )


@router.get(
    "/companies/{company_id}/history",
    response_model=ContactHistoryResponse,
    summary="View enrichment runs and verification history for a company",
)
def get_company_contact_history(
    company_id: str,
    repo: ContactsRepository = Depends(_get_repo),
) -> ContactHistoryResponse:
    company = repo.get_company(company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    history = repo.get_company_history(company)
    return ContactHistoryResponse.model_validate(history, from_attributes=True)


@router.get(
    "/{contact_id}",
    response_model=BusinessContactResponse,
    summary="Retrieve a single business contact with sources and verification history",
)
def get_contact_detail(
    contact_id: str,
    repo: ContactsRepository = Depends(_get_repo),
) -> BusinessContactResponse:
    contact = repo.get_contact(contact_id)
    if contact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")
    return BusinessContactResponse.model_validate(contact, from_attributes=True)


@router.patch(
    "/{contact_id}",
    response_model=BusinessContactResponse,
    summary="Update a contact value, verification status, preferred flag, or notes",
)
def update_contact(
    contact_id: str,
    payload: ContactUpdateRequest,
    repo: ContactsRepository = Depends(_get_repo),
) -> BusinessContactResponse:
    contact = repo.get_contact(contact_id)
    if contact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")
    try:
        updated = repo.update_contact(
            contact,
            contact_value=payload.contact_value,
            verification_status=payload.verification_status,
            confidence_level=payload.confidence_level,
            platform_label=payload.platform_label,
            is_preferred=payload.is_preferred,
            notes=payload.notes,
            verification_note=payload.verification_note,
        )
    except ContactValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except ContactConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return BusinessContactResponse.model_validate(updated, from_attributes=True)
