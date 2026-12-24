"""REST endpoints to create, retrieve, update, and list companies."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.repositories.company_repo import CompanyRepository, DuplicateCompanyError
from app.db.session import get_db
from app.schemas.company import (
    CompanyCreate,
    CompanyDetailResponse,
    CompanyListResponse,
    CompanyRead,
    CompanyUpdate,
    CrmStage,
    WebsiteStatus,
)

router = APIRouter(prefix="/companies", tags=["companies"])


@router.post(
    "",
    response_model=CompanyRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a company record",
)
def create_company(
    payload: CompanyCreate,
    db: Session = Depends(get_db),
) -> CompanyRead:
    """Validate and persist a new company record (real or clearly marked mock)."""
    repo = CompanyRepository(db)
    try:
        company = repo.create(payload)
    except DuplicateCompanyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return CompanyRead.model_validate(company)


@router.get(
    "",
    response_model=CompanyListResponse,
    summary="List companies with optional filters and pagination",
)
def list_companies(
    search: str | None = Query(default=None, max_length=200),
    country: str | None = Query(default=None, max_length=100),
    city: str | None = Query(default=None, max_length=120),
    crm_stage: CrmStage | None = Query(default=None),
    website_status: WebsiteStatus | None = Query(default=None),
    is_mock: bool | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> CompanyListResponse:
    """Return a filtered, paginated list of stored companies."""
    repo = CompanyRepository(db)
    items, total = repo.list_companies(
        search=search,
        country=country,
        city=city,
        crm_stage=crm_stage,
        website_status=website_status,
        is_mock=is_mock,
        limit=limit,
        offset=offset,
    )
    return CompanyListResponse(
        items=[CompanyRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{company_id}",
    response_model=CompanyDetailResponse,
    summary="Retrieve a single company by ID",
)
def get_company(
    company_id: str,
    db: Session = Depends(get_db),
) -> CompanyDetailResponse:
    """Return company details along with counts of linked sources, audits, signals, and drafts."""
    repo = CompanyRepository(db)
    company = repo.get_by_id(company_id)
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )

    counts = repo.get_related_counts(company.id)
    base_data = CompanyRead.model_validate(company).model_dump()
    return CompanyDetailResponse(**base_data, **counts)


@router.patch(
    "/{company_id}",
    response_model=CompanyRead,
    summary="Partially update a company record",
)
def update_company(
    company_id: str,
    payload: CompanyUpdate,
    db: Session = Depends(get_db),
) -> CompanyRead:
    """Update one or more fields on an existing company record."""
    repo = CompanyRepository(db)
    company = repo.get_by_id(company_id)
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )

    try:
        updated = repo.update(company, payload)
    except DuplicateCompanyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return CompanyRead.model_validate(updated)
