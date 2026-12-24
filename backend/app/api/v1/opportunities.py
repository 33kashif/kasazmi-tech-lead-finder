"""REST API endpoints for Phase 6 Public Hiring & Growth Opportunity Discovery."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.repositories.opportunities_repo import OpportunitiesRepository
from app.db.session import get_db
from app.schemas.opportunities import (
    ConfidenceLevel,
    OpportunitiesMetaResponse,
    OpportunitySort,
    PublicOpportunityDetailResponse,
    PublicOpportunityListResponse,
    ScanOpportunitiesRequest,
    ScanOpportunitiesResponse,
    ScanSourceResult,
    SourceCatalogItem,
)
from app.services.opportunities.classifier import OPPORTUNITY_LABELS, OpportunityType
from app.services.opportunities.connectors import (
    SOURCE_CATALOG,
    PublicSourceError,
    fetch_custom_rss_feed,
    fetch_public_source,
    get_opportunities_limiter,
)
from app.services.radar.scoring import PriorityTier

router = APIRouter(prefix="/opportunities", tags=["public-opportunities"])

POLICY_NOTICE = (
    "Uses only free, publicly accessible job feeds and permitted RSS/Atom feeds. "
    "LinkedIn, login-protected sites, paywalls, and CAPTCHAs are NEVER scraped. "
    "Old vacancies auto-expire and ordinary non-digital expansion news earns 0 Radar points."
)


@router.get(
    "/meta",
    response_model=OpportunitiesMetaResponse,
    summary="List permitted free public opportunity sources and classifications",
)
def get_opportunities_meta() -> OpportunitiesMetaResponse:
    settings = get_settings()
    return OpportunitiesMetaResponse(
        sources=[SourceCatalogItem(**s) for s in SOURCE_CATALOG],
        categories=dict(OPPORTUNITY_LABELS),
        policy_notice=POLICY_NOTICE,
        max_age_days=settings.opportunities_max_age_days,
        rate_limit=get_opportunities_limiter().stats(),
    )


@router.post(
    "/scan",
    response_model=ScanOpportunitiesResponse,
    summary="Scan selected free public feeds & optional SSRF-safe RSS feed",
)
def scan_public_opportunities(
    payload: ScanOpportunitiesRequest,
    db: Session = Depends(get_db),
) -> ScanOpportunitiesResponse:
    repo = OpportunitiesRepository(db)
    results: list[ScanSourceResult] = []
    total_fetched = 0
    total_created = 0
    total_dups = 0
    total_signals = 0
    total_scores = 0

    for source_key in dict.fromkeys(payload.sources):
        try:
            raw_items, from_cache = fetch_public_source(
                db,
                source_key,
                use_cache=payload.use_cache,
            )
            stats = repo.ingest_raw_items(
                raw_items,
                location_keyword=payload.location_keyword,
            )
            total_fetched += len(raw_items)
            total_created += stats["opportunities_created"]
            total_dups += stats["duplicates_skipped"]
            total_signals += stats["signals_synced"]
            total_scores += stats["scores_updated"]
            results.append(
                ScanSourceResult(
                    source=source_key,
                    status="ok",
                    from_cache=from_cache,
                    items_fetched=len(raw_items),
                    opportunities_created=stats["opportunities_created"],
                    duplicates_skipped=stats["duplicates_skipped"],
                )
            )
        except PublicSourceError as exc:
            results.append(
                ScanSourceResult(
                    source=source_key,
                    status="error",
                    message=str(exc),
                )
            )

    if payload.custom_rss_url and payload.custom_rss_url.strip():
        try:
            raw_rss, from_cache = fetch_custom_rss_feed(
                db,
                payload.custom_rss_url.strip(),
                use_cache=payload.use_cache,
                default_country=payload.default_country,
                default_city=payload.default_city,
            )
            stats = repo.ingest_raw_items(
                raw_rss,
                location_keyword=payload.location_keyword,
            )
            total_fetched += len(raw_rss)
            total_created += stats["opportunities_created"]
            total_dups += stats["duplicates_skipped"]
            total_signals += stats["signals_synced"]
            total_scores += stats["scores_updated"]
            results.append(
                ScanSourceResult(
                    source="custom_rss",
                    status="ok",
                    from_cache=from_cache,
                    items_fetched=len(raw_rss),
                    opportunities_created=stats["opportunities_created"],
                    duplicates_skipped=stats["duplicates_skipped"],
                )
            )
        except PublicSourceError as exc:
            results.append(
                ScanSourceResult(
                    source="custom_rss",
                    status="error",
                    message=str(exc),
                )
            )

    any_ok = any(r.status == "ok" for r in results)
    job_status = "completed" if any_ok else "failed"
    err_msg = None if any_ok else "; ".join(r.message or r.source for r in results if r.status == "error")
    job = repo.record_scan_job(
        sources=list(payload.sources) + (["custom_rss"] if payload.custom_rss_url else []),
        total_fetched=total_fetched,
        total_created=total_created,
        total_duplicates=total_dups,
        signals_synced=total_signals,
        status=job_status,
        error_message=err_msg,
    )

    return ScanOpportunitiesResponse(
        scan_job_id=job.id,
        results=results,
        total_fetched=total_fetched,
        total_created=total_created,
        total_duplicates_skipped=total_dups,
        signals_synced=total_signals,
        scores_updated=total_scores,
    )


@router.get(
    "",
    response_model=PublicOpportunityListResponse,
    summary="List, filter, search, and sort discovered public opportunities",
)
def list_public_opportunities(
    search: str | None = Query(default=None, max_length=200),
    country: str | None = Query(default=None, max_length=100),
    city: str | None = Query(default=None, max_length=120),
    industry: str | None = Query(default=None, max_length=120),
    opportunity_type: OpportunityType | None = Query(default=None),
    confidence_level: ConfidenceLevel | None = Query(default=None),
    priority: PriorityTier | None = Query(default=None),
    discovered_days: int | None = Query(default=None, ge=1, le=365),
    data_type: str = Query(default="real", pattern="^(real|mock|all)$"),
    sort_by: OpportunitySort = Query(default="newest_discovered"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PublicOpportunityListResponse:
    discovered_after = (
        datetime.now(timezone.utc) - timedelta(days=discovered_days)
        if discovered_days is not None
        else None
    )
    repo = OpportunitiesRepository(db)
    data = repo.list_opportunities(
        search=search,
        country=country,
        city=city,
        industry=industry,
        opportunity_type=opportunity_type,
        confidence_level=confidence_level,
        priority=priority,
        discovered_after=discovered_after,
        data_type=data_type,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )
    return PublicOpportunityListResponse(**data)


@router.get(
    "/{opportunity_id}",
    response_model=PublicOpportunityDetailResponse,
    summary="Get full evidence, source link, and Radar score impact for one opportunity",
)
def get_public_opportunity_detail(
    opportunity_id: str,
    db: Session = Depends(get_db),
) -> PublicOpportunityDetailResponse:
    repo = OpportunitiesRepository(db)
    detail = repo.get_detail(opportunity_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Public opportunity not found.",
        )
    return PublicOpportunityDetailResponse(**detail)
