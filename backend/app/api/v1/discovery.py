"""REST API endpoints for Phase 4 OpenStreetMap live business discovery."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.models import ScanJob
from app.db.repositories.discovery_repo import DiscoveryRepository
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

    try:
        businesses, from_cache, query_summary = fetch_overpass_businesses(
            db,
            latitude=latitude,
            longitude=longitude,
            radius_km=payload.radius_km,
            city=city,
            country=country,
            industries=industries,
            use_cache=payload.use_cache,
            max_elements=payload.max_elements,
        )
    except OverpassServiceError as exc:
        # Log failed scan gracefully without exposing internal stack traces.
        db.add(
            ScanJob(
                scan_type="osm",
                query_params={
                    "city": city,
                    "country": country,
                    "radius_km": payload.radius_km,
                    "industries": industries,
                },
                data_mode="live",
                status="failed",
                error_message=str(exc),
                started_at=datetime.now(timezone.utc),
                finished_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    repo = DiscoveryRepository(db)
    stats = repo.persist_osm_results(
        businesses,
        query_params={
            "city": city,
            "country": country,
            "latitude": latitude,
            "longitude": longitude,
            "radius_km": payload.radius_km,
            "industries": industries,
        },
        from_cache=from_cache,
    )
    return DiscoverRunResponse(
        **stats,
        query_summary=query_summary,
        attribution_text=OSM_ATTRIBUTION,
        license_url=OSM_LICENSE_URL,
        completeness_notice=COMPLETENESS_NOTICE,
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
