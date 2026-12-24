"""Integration tests for Phase 4 Discovery API, REAL/MOCK separation, CRM save, and Radar rules."""

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Company, OpportunitySignal
from app.services.connectors.osm_overpass import (
    DiscoveredBusiness,
    OverpassServiceError,
)


def _mock_dubai_businesses() -> list[DiscoveredBusiness]:
    return [
        DiscoveredBusiness(
            osm_id="node/91001",
            osm_url="https://www.openstreetmap.org/node/91001",
            legal_name="Oasis Guard Security Services",
            industry="Security companies",
            country="UAE",
            city="Dubai",
            full_address="Business Bay Tower A, Dubai",
            latitude=25.1869,
            longitude=55.2651,
            website_url="https://oasis-guard.example",
            website_status="active",
            public_phone="+971 4 555 9101",
            public_contact_email="sales@oasis-guard.example",
            raw_tags={"name": "Oasis Guard Security Services", "office": "security"},
        ),
        DiscoveredBusiness(
            osm_id="way/91002",
            osm_url="https://www.openstreetmap.org/way/91002",
            legal_name="DuneSpark Facility Maintenance",
            industry="Maintenance companies",
            country="UAE",
            city="Dubai",
            full_address=None,
            latitude=25.1890,
            longitude=55.2700,
            website_url=None,
            website_status="none_found",
            public_phone=None,
            public_contact_email=None,
            raw_tags={"name": "DuneSpark Facility Maintenance", "office": "maintenance"},
        ),
    ]


def test_discovery_meta_includes_dubai_and_all_six_industries(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/discovery/meta")
    assert resp.status_code == 200
    body = resp.json()
    assert body["default_country"] == "UAE"
    assert any("Dubai" in area["label"] for area in body["areas"])
    keys = {item["key"] for item in body["industries"]}
    assert keys == {
        "security",
        "cleaning",
        "maintenance",
        "construction",
        "real_estate",
        "logistics",
    }
    assert "OpenStreetMap" in body["attribution_text"]


def test_discover_persists_real_records_dedupes_and_protects_manual_edits(
    api_client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        "app.api.v1.discovery.fetch_overpass_businesses",
        lambda *_args, **_kwargs: (_mock_dubai_businesses(), False, "dubai mocked scan"),
    )

    # Seed Phase 3 MOCK data too so we verify strict REAL vs MOCK separation.
    assert api_client.post("/api/v1/radar/seed-mock").status_code == 200

    run_1 = api_client.post(
        "/api/v1/discovery/discover",
        json={
            "area_id": "dubai_business_bay",
            "city": "Dubai",
            "country": "UAE",
            "radius_km": 3.0,
            "industries": ["security", "maintenance"],
        },
    )
    assert run_1.status_code == 200
    r1 = run_1.json()
    assert r1["items_fetched"] == 2
    assert r1["companies_created"] == 2
    assert r1["duplicates_skipped"] == 0
    assert r1["signals_created"] == 1  # Only DuneSpark lacks OSM website

    # Verify REAL and MOCK stay cleanly separated!
    real_list = api_client.get("/api/v1/discovery/businesses", params={"data_type": "real"}).json()
    assert real_list["total"] == 2
    assert all(item["is_mock"] is False for item in real_list["items"])

    mock_list = api_client.get("/api/v1/discovery/businesses", params={"data_type": "mock"}).json()
    assert mock_list["total"] == 18
    assert all(item["is_mock"] is True for item in mock_list["items"])

    # Verify DuneSpark's missing OSM website is labeled cautiously and earns 0 Radar points!
    dunespark = next(i for i in real_list["items"] if i["legal_name"] == "DuneSpark Facility Maintenance")
    assert dunespark["website_status_label"] == "No official website found in checked sources."
    assert dunespark["radar_score"] == 0
    assert dunespark["has_unverified_signals"] is True

    sig = db_session.scalar(
        select(OpportunitySignal).where(OpportunitySignal.company_id == dunespark["id"])
    )
    assert sig is not None
    assert sig.is_verified is False

    # Manually edit DuneSpark's phone and website URL, then re-run discovery.
    patch_resp = api_client.patch(
        f"/api/v1/companies/{dunespark['id']}",
        json={
            "public_phone": "+971 4 999 0000",
            "website_url": "https://dunespark-verified.example",
        },
    )
    assert patch_resp.status_code == 200

    # Re-discovering the same OSM businesses must NOT duplicate or overwrite manual edits!
    run_2 = api_client.post(
        "/api/v1/discovery/discover",
        json={
            "area_id": "dubai_business_bay",
            "city": "Dubai",
            "country": "UAE",
            "radius_km": 3.0,
            "industries": ["security", "maintenance"],
        },
    )
    assert run_2.status_code == 200
    assert run_2.json()["companies_created"] == 0
    assert run_2.json()["duplicates_skipped"] == 2

    refreshed = api_client.get(f"/api/v1/discovery/businesses/{dunespark['id']}").json()
    assert refreshed["public_phone"] == "+971 4 999 0000"
    assert refreshed["website_url"] == "https://dunespark-verified.example"
    assert "public_phone" in refreshed["manually_edited_fields"]

    assert (
        int(db_session.scalar(select(func.count()).select_from(Company).where(Company.is_mock.is_(False))) or 0)
        == 2
    )


def test_discovery_filters_and_save_to_crm(api_client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.v1.discovery.fetch_overpass_businesses",
        lambda *_args, **_kwargs: (_mock_dubai_businesses(), True, "cached dubai scan"),
    )
    api_client.post(
        "/api/v1/discovery/discover",
        json={"area_id": "dubai_business_bay", "radius_km": 3.0, "industries": ["security", "maintenance"]},
    )

    with_site = api_client.get("/api/v1/discovery/businesses", params={"website": "available"}).json()
    assert with_site["total"] == 1
    assert with_site["items"][0]["legal_name"] == "Oasis Guard Security Services"

    no_site = api_client.get("/api/v1/discovery/businesses", params={"website": "not_found"}).json()
    assert no_site["total"] == 1
    assert no_site["items"][0]["legal_name"] == "DuneSpark Facility Maintenance"

    with_email = api_client.get("/api/v1/discovery/businesses", params={"contact": "email"}).json()
    assert with_email["total"] == 1

    # Save Oasis Guard to CRM
    target_id = with_site["items"][0]["id"]
    save_resp = api_client.post("/api/v1/discovery/save-to-crm", json={"company_ids": [target_id]})
    assert save_resp.status_code == 200
    assert save_resp.json()["saved_count"] == 1

    # Saving again reports already_saved cleanly.
    save_again = api_client.post("/api/v1/discovery/save-to-crm", json={"company_ids": [target_id]})
    assert save_again.json()["already_saved_count"] == 1

    stats = api_client.get("/api/v1/discovery/stats").json()
    assert stats["total_real_businesses"] == 2
    assert stats["with_website"] == 1
    assert stats["website_not_found"] == 1
    assert stats["saved_to_crm"] == 1


def test_discover_surfaces_friendly_error_on_overpass_failure(
    api_client: TestClient,
    monkeypatch,
) -> None:
    def fail_overpass(*_args, **_kwargs):
        raise OverpassServiceError("Overpass server temporarily busy.", status_code=503)

    monkeypatch.setattr("app.api.v1.discovery.fetch_overpass_businesses", fail_overpass)

    resp = api_client.post(
        "/api/v1/discovery/discover",
        json={"area_id": "dubai_business_bay", "radius_km": 3.0, "industries": ["security"]},
    )
    assert resp.status_code == 503
    assert "temporarily busy" in resp.json()["detail"]


def test_discover_rejects_invalid_area_and_radius(api_client: TestClient) -> None:
    assert (
        api_client.post(
            "/api/v1/discovery/discover",
            json={"area_id": "unknown_city", "radius_km": 3.0},
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/discovery/discover",
            json={"area_id": "dubai_business_bay", "radius_km": 100.0},
        ).status_code
        == 422
    )
