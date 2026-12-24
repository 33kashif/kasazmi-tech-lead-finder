"""REST API endpoints for Phase 4 OpenStreetMap live business discovery."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.models import ScanJob
from app.db.repositories.discovery_repo import DiscoveryRepository
from app.db.repositories.provider_repo import ProviderStatusRepository
from app.db.session import get_db
from app.schemas.discovery import (
    AreaPresetItem,
    ContactFilter,
    DataFilter,
    DiscoveredBusinessDetailResponse,
    DiscoveredBusinessListResponse,
    DiscoverRequest,
    DiscoverRunResponse,
    DiscoveryMetaResponse,
    DiscoveryStatsResponse,
    IndustryOptionItem,
    SaveToCrmRequest,
    SaveToCrmResponse,
    WebsiteFilter,
)
from app.services.connectors.osm_overpass import (
    AREA_PRESETS,
    INDUSTRY_DEFINITIONS,
    OSM_ATTRIBUTION,
    OSM_LICENSE_URL,
    OverpassServiceError,
    fetch_overpass_businesses,
    get_overpass_limiter,
)
from app.services.connectors.tavily_search import (
    TavilyServiceError,
    search_tavily_businesses,
)

router = APIRouter(prefix="/discovery", tags=["business-discovery"])

COMPLETENESS_NOTICE = (
    "OpenStreetMap is community-maintained and does not guarantee complete or exhaustive "
    "listings for every industry. Missing website tags mean 'Website not found in available "
    "sources' — not confirmed absence."
)


@router.get(
    "/meta",
    response_model=DiscoveryMetaResponse,
    summary="List curated search areas, target industries, ODbL notice, and rate limit status",
)
def get_discovery_meta() -> DiscoveryMetaResponse:
    return DiscoveryMetaResponse(
        default_country="UAE",
        default_area_id="dubai_business_bay",
        areas=[
            AreaPresetItem(
                id=a.id,
                label=a.label,
                city=a.city,
                country=a.country,
                latitude=a.latitude,
                longitude=a.longitude,
                default_radius_km=a.default_radius_km,
            )
            for a in AREA_PRESETS
        ],
        industries=[
            IndustryOptionItem(key=key, label=info["label"])  # type: ignore[arg-type]
            for key, info in INDUSTRY_DEFINITIONS.items()
        ],
        attribution_text=OSM_ATTRIBUTION,
        license_url=OSM_LICENSE_URL,
        completeness_notice=COMPLETENESS_NOTICE,
        rate_limit=get_overpass_limiter().stats(),
    )


@router.post(
    "/discover",
    response_model=DiscoverRunResponse,
    summary="Discover real publicly listed businesses via OpenStreetMap Overpass API",
)
def discover_businesses(
    payload: DiscoverRequest,
    db: Session = Depends(get_db),
) -> DiscoverRunResponse:
    """Query cached/rate-limited Overpass API, store REAL companies, and sync Radar safely."""
    preset = None
    if payload.area_id:
        preset = next((a for a in AREA_PRESETS if a.id == payload.area_id), None)
        if preset is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unknown area_id preset.",
            )

    latitude = payload.latitude if payload.latitude is not None else preset.latitude  # type: ignore[union-attr]
    longitude = payload.longitude if payload.longitude is not None else preset.longitude  # type: ignore[union-attr]
    city = preset.city if (preset and payload.city == "Dubai" and preset.city != "Dubai") else payload.city.strip()
    country = preset.country if (preset and payload.country == "UAE" and preset.country != "UAE") else payload.country.strip()
    industries = list(payload.industries) if payload.industries else list(INDUSTRY_DEFINITIONS.keys())
    prov_repo = ProviderStatusRepository(db)
    repo = DiscoveryRepository(db)
    providers_used: list[dict[str, object]] = []
    provider_errors: list[dict[str, object]] = []

    osm_stats: dict[str, object] | None = None
    query_parts: list[str] = []
    any_cache = False
    total_fetched = 0
    total_created = 0
    total_updated = 0
    total_dups = 0
    total_signals = 0
    total_scores = 0
    scan_job_id = "tavily-only"
    discovered_at = datetime.now(timezone.utc)

    # 1. OpenStreetMap / Overpass provider
    if payload.provider in {"osm", "both"}:
        try:
            businesses, from_cache, query_summary = fetch_overpass_businesses(
                db,
                latitude=latitude,
                longitude=longitude,
                radius_km=payload.radius_km,
                city=city,
                country=country,
                industries=industries,
                business_name=payload.business_name,
                use_cache=payload.use_cache,
                max_elements=payload.max_elements,
            )
            osm_stats = repo.persist_osm_results(
                businesses,
                query_params={
                    "city": city,
                    "country": country,
                    "latitude": latitude,
                    "longitude": longitude,
                    "radius_km": payload.radius_km,
                    "industries": industries,
                    "business_name": payload.business_name,
                },
                from_cache=from_cache,
            )
            prov_repo.record_success("osm_overpass", records_retrieved=len(businesses), http_status=200)
            providers_used.append({"provider": "osm_overpass", "status": "ok", "from_cache": from_cache, "count": len(businesses)})
            query_parts.append(query_summary)
            any_cache = any_cache or from_cache
            scan_job_id = str(osm_stats["scan_job_id"])
            discovered_at = osm_stats["discovered_at"]  # type: ignore[assignment]
            total_fetched += int(osm_stats["items_fetched"])  # type: ignore[arg-type]
            total_created += int(osm_stats["companies_created"])  # type: ignore[arg-type]
            total_updated += int(osm_stats["companies_updated"])  # type: ignore[arg-type]
            total_dups += int(osm_stats["duplicates_skipped"])  # type: ignore[arg-type]
            total_signals += int(osm_stats["signals_created"])  # type: ignore[arg-type]
            total_scores += int(osm_stats["scores_calculated"])  # type: ignore[arg-type]
        except OverpassServiceError as exc:
            prov_repo.record_error("osm_overpass", error_message=str(exc), http_status=exc.status_code)
            db.add(
                ScanJob(
                    scan_type="osm",
                    query_params={
                        "city": city,
                        "country": country,
                        "radius_km": payload.radius_km,
                        "industries": industries,
                        "business_name": payload.business_name,
                    },
                    data_mode="live",
                    status="failed",
                    error_message=str(exc),
                    started_at=datetime.now(timezone.utc),
                    finished_at=datetime.now(timezone.utc),
                )
            )
            db.commit()
            if payload.provider == "osm":
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            provider_errors.append({
                "provider": "osm_overpass",
                "error": str(exc),
                "fix": "Retry shortly, reduce radius, or inspect Providers page.",
            })

    # 2. Optional Tavily Search API provider (never silently falls back to mock data!)
    if payload.provider in {"tavily", "both"}:
        industry_label = INDUSTRY_DEFINITIONS[industries[0]]["label"] if industries else "Business"
        if payload.business_name and payload.business_name.strip():
            tavily_query = f'"{payload.business_name.strip()}" {city} {country} official website'
        else:
            tavily_query = f"{industry_label} in {city} {country} official website"
        try:
            t_results, t_cache, t_status = search_tavily_businesses(
                db,
                query=tavily_query,
                industry=industry_label,
                city=city,
                country=country,
                use_cache=payload.use_cache,
            )
            t_stats = repo.persist_tavily_results(
                t_results,
                query_params={"query": tavily_query, "city": city, "country": country},
                from_cache=t_cache,
            )
            prov_repo.record_success("tavily_search", records_retrieved=len(t_results), http_status=t_status)
            providers_used.append({"provider": "tavily_search", "status": "ok", "from_cache": t_cache, "count": len(t_results)})
            query_parts.append(f"tavily='{tavily_query}'")
            any_cache = any_cache or t_cache
            total_fetched += int(t_stats["items_fetched"])
            total_created += int(t_stats["companies_created"])
            total_updated += int(t_stats["companies_updated"])
            total_dups += int(t_stats["duplicates_skipped"])
        except TavilyServiceError as exc:
            prov_repo.record_error(
                "tavily_search",
                error_message=str(exc),
                http_status=exc.http_status,
                connected=False if exc.status_code == 503 else None,
            )
            if payload.provider == "tavily":
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            provider_errors.append({
                "provider": "tavily_search",
                "error": str(exc),
                "fix": "Set TAVILY_API_KEY in backend/.env (never frontend/.env) and restart FastAPI.",
            })

    if not providers_used and provider_errors:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="; ".join(str(e["error"]) for e in provider_errors),
        )

    return DiscoverRunResponse(
        scan_job_id=scan_job_id,
        from_cache=any_cache,
        items_fetched=total_fetched,
        companies_created=total_created,
        companies_updated=total_updated,
        duplicates_skipped=total_dups,
        signals_created=total_signals,
        scores_calculated=total_scores,
        discovered_at=discovered_at,
        query_summary=" | ".join(query_parts),
        attribution_text=OSM_ATTRIBUTION,
        license_url=OSM_LICENSE_URL,
        completeness_notice=COMPLETENESS_NOTICE,
        providers_used=providers_used,
        provider_errors=provider_errors,
    )


@router.get(
    "/businesses",
    response_model=DiscoveredBusinessListResponse,
    summary="List, search, and filter discovered businesses (REAL separated from MOCK)",
)
def list_discovered_businesses(
    search: str | None = Query(default=None, max_length=200),
    industry: str | None = Query(default=None, max_length=120),
    city: str | None = Query(default=None, max_length=120),
    country: str | None = Query(default=None, max_length=100),
    website: WebsiteFilter = Query(default="all"),
    contact: ContactFilter = Query(default="all"),
    data_type: DataFilter = Query(default="real"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> DiscoveredBusinessListResponse:
    repo = DiscoveryRepository(db)
    data = repo.list_businesses(
        search=search,
        industry=industry,
        city=city,
        country=country,
        website_filter=website,
        contact_filter=contact,
        data_filter=data_type,
        limit=limit,
        offset=offset,
    )
    return DiscoveredBusinessListResponse(
        **data,
        attribution_text=OSM_ATTRIBUTION,
        license_url=OSM_LICENSE_URL,
    )


@router.get(
    "/stats",
    response_model=DiscoveryStatsResponse,
    summary="Get OpenStreetMap discovery statistics and recent scan jobs",
)
def get_discovery_stats(db: Session = Depends(get_db)) -> DiscoveryStatsResponse:
    repo = DiscoveryRepository(db)
    stats = repo.get_stats()
    return DiscoveryStatsResponse(
        **stats,
        attribution_text=OSM_ATTRIBUTION,
        rate_limit=get_overpass_limiter().stats(),
    )


@router.post(
    "/save-to-crm",
    response_model=SaveToCrmResponse,
    summary="Save selected discovered businesses into the CRM",
)
def save_businesses_to_crm(
    payload: SaveToCrmRequest,
    db: Session = Depends(get_db),
) -> SaveToCrmResponse:
    repo = DiscoveryRepository(db)
    result = repo.save_to_crm(payload.company_ids)
    return SaveToCrmResponse(**result)


@router.get(
    "/businesses/{company_id}",
    response_model=DiscoveredBusinessDetailResponse,
    summary="Get full details, source links, and Radar signals for a discovered business",
)
def get_discovered_business_detail(
    company_id: str,
    db: Session = Depends(get_db),
) -> DiscoveredBusinessDetailResponse:
    repo = DiscoveryRepository(db)
    detail = repo.get_business_detail(company_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )
    return DiscoveredBusinessDetailResponse(**detail)


@router.get(
    "/fit-score/{company_id}",
    summary="Compute explainable 7-factor Opportunity Fit Score (0-100)",
)
def get_company_fit_score(
    company_id: str,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    score = DiscoveryRepository(db).compute_company_fit_score(company_id)
    if score is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    return score
