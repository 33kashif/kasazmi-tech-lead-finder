"""REST API endpoints for Opportunity Radar (Phase 3: MOCK data only, deterministic engine)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.repositories.radar_repo import RadarRepository
from app.db.seed_mock import seed_mock_radar_data
from app.db.session import get_db
from app.schemas.radar import (
    DuplicateListResponse,
    DuplicatePairItem,
    RadarListResponse,
    RadarOpportunityDetailResponse,
    RecalculateRequest,
    RecalculateResponse,
    SeedMockResponse,
    SortOption,
)
from app.services.radar.scoring import PriorityTier

router = APIRouter(prefix="/radar", tags=["opportunity-radar"])


@router.post(
    "/seed-mock",
    response_model=SeedMockResponse,
    summary="Idempotently seed 18 clearly labeled fictional MOCK companies",
)
def seed_mock_data(db: Session = Depends(get_db)) -> SeedMockResponse:
    """Populate fictional Phase 3 test data labeled `is_mock = True` without duplicating rows."""
    result = seed_mock_radar_data(db, actor="api_seed_mock")
    return SeedMockResponse(**result)


@router.post(
    "/recalculate",
    response_model=RecalculateResponse,
    summary="Recalculate deterministic Opportunity Radar scores",
)
def recalculate_radar_scores(
    payload: RecalculateRequest | None = None,
    db: Session = Depends(get_db),
) -> RecalculateResponse:
    """Re-run scoring engine for all companies (or one company_id) without creating duplicates."""
    repo = RadarRepository(db)
    company_id = payload.company_id if payload else None
    result = repo.recalculate_scores(company_id=company_id)
    return RecalculateResponse(**result)


@router.get(
    "/opportunities",
    response_model=RadarListResponse,
    summary="List ranked Opportunity Radar leads with filters and sorting",
)
def list_opportunities(
    search: str | None = Query(default=None, max_length=200),
    industry: str | None = Query(default=None, max_length=120),
    location: str | None = Query(default=None, max_length=160),
    priority: PriorityTier | None = Query(default=None),
    min_score: int = Query(default=0, ge=0, le=100),
    max_score: int = Query(default=100, ge=0, le=100),
    is_mock: bool | None = Query(default=None),
    sort_by: SortOption = Query(default="score_desc"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> RadarListResponse:
    """Query scored Opportunity Radar entries with transparent summary stats."""
    if min_score > max_score:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="min_score cannot be greater than max_score.",
        )

    repo = RadarRepository(db)
    data = repo.list_opportunities(
        search=search,
        industry=industry,
        location=location,
        priority=priority,
        min_score=min_score,
        max_score=max_score,
        is_mock=is_mock,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )
    return RadarListResponse(**data)


@router.get(
    "/duplicates",
    response_model=DuplicateListResponse,
    summary="Detect potential duplicate companies with plain-English explanations",
)
def list_duplicate_candidates(db: Session = Depends(get_db)) -> DuplicateListResponse:
    """Run conservative duplicate detection across stored companies."""
    repo = RadarRepository(db)
    matches = repo.find_duplicates()
    pairs = [
        DuplicatePairItem(
            company_a_id=m.company_a_id,
            company_a_name=m.company_a_name,
            company_b_id=m.company_b_id,
            company_b_name=m.company_b_name,
            confidence=m.confidence,
            match_type=m.match_type,
            recommended_action=m.recommended_action,
            reasons=m.reasons,
            is_mock_pair=m.is_mock_pair,
        )
        for m in matches
    ]
    return DuplicateListResponse(total_pairs=len(pairs), pairs=pairs)


@router.get(
    "/opportunities/{company_id}",
    response_model=RadarOpportunityDetailResponse,
    summary="Get full Opportunity Radar scoring breakdown for one company",
)
def get_opportunity_detail(
    company_id: str,
    db: Session = Depends(get_db),
) -> RadarOpportunityDetailResponse:
    """Return transparent category math, signal evidence, sources, audit, and duplicate notes."""
    repo = RadarRepository(db)
    detail = repo.get_opportunity_detail(company_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )
    return RadarOpportunityDetailResponse(**detail)
