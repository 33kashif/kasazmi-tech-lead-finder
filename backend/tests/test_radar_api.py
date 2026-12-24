"""Integration tests for Phase 3 Opportunity Radar API, mock seed idempotency, and DB sync."""

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Company, OpportunityScore, OpportunitySignal


def test_seed_mock_creates_18_labeled_companies_and_is_idempotent(
    api_client: TestClient,
    db_session: Session,
) -> None:
    first = api_client.post("/api/v1/radar/seed-mock")
    assert first.status_code == 200
    body1 = first.json()
    assert body1["is_mock"] is True
    assert body1["companies_created"] == 18

    count_companies_1 = int(db_session.scalar(select(func.count()).select_from(Company)) or 0)
    count_signals_1 = int(db_session.scalar(select(func.count()).select_from(OpportunitySignal)) or 0)
    count_scores_1 = int(db_session.scalar(select(func.count()).select_from(OpportunityScore)) or 0)
    assert count_companies_1 == 18
    assert count_scores_1 == 18
    assert count_signals_1 >= 30

    # Every seeded record must explicitly be marked is_mock = True.
    non_mock_count = int(
        db_session.scalar(select(func.count()).select_from(Company).where(Company.is_mock.is_(False)))
        or 0
    )
    assert non_mock_count == 0

    # Re-seeding MUST NOT duplicate companies, signals, or scores.
    second = api_client.post("/api/v1/radar/seed-mock")
    assert second.status_code == 200
    body2 = second.json()
    assert body2["companies_created"] == 0
    assert body2["companies_existing"] == 18

    assert int(db_session.scalar(select(func.count()).select_from(Company)) or 0) == count_companies_1
    assert int(db_session.scalar(select(func.count()).select_from(OpportunitySignal)) or 0) == count_signals_1
    assert int(db_session.scalar(select(func.count()).select_from(OpportunityScore)) or 0) == count_scores_1


def test_recalculate_updates_scores_without_duplicates(
    api_client: TestClient,
    db_session: Session,
) -> None:
    api_client.post("/api/v1/radar/seed-mock")
    before = int(db_session.scalar(select(func.count()).select_from(OpportunityScore)) or 0)

    recalc = api_client.post("/api/v1/radar/recalculate", json={})
    assert recalc.status_code == 200
    body = recalc.json()
    assert body["companies_scored"] == 18
    assert body["scores_created"] == 0
    assert body["scores_updated"] == 18

    after = int(db_session.scalar(select(func.count()).select_from(OpportunityScore)) or 0)
    assert after == before == 18


def test_radar_filters_sorting_tiers_and_detail_breakdown(api_client: TestClient) -> None:
    api_client.post("/api/v1/radar/seed-mock")

    feed = api_client.get("/api/v1/radar/opportunities")
    assert feed.status_code == 200
    data = feed.json()
    assert data["contains_mock_data"] is True
    assert data["summary"]["total_opportunities"] == 18
    assert data["summary"]["hot_count"] >= 1
    assert data["summary"]["warm_count"] >= 1
    assert data["summary"]["watch_count"] >= 1
    assert data["summary"]["duplicate_alerts_count"] >= 1

    # Verify descending score sort
    scores = [item["total_score"] for item in data["items"]]
    assert scores == sorted(scores, reverse=True)

    # Filter Hot only
    hot_resp = api_client.get("/api/v1/radar/opportunities", params={"priority": "hot"})
    assert hot_resp.status_code == 200
    for item in hot_resp.json()["items"]:
        assert item["total_score"] >= 80
        assert item["priority_tier"] == "hot"

    # Filter by industry + location
    health_resp = api_client.get(
        "/api/v1/radar/opportunities",
        params={"industry": "Healthcare", "location": "Bengaluru"},
    )
    assert health_resp.status_code == 200
    assert health_resp.json()["total"] == 1
    assert health_resp.json()["items"][0]["legal_name"] == "Harborlight Dental Studio"

    # Sort by newest_signal
    newest_resp = api_client.get("/api/v1/radar/opportunities", params={"sort_by": "newest_signal"})
    assert newest_resp.status_code == 200
    dates = [item["newest_signal_at"] for item in newest_resp.json()["items"]]
    assert dates == sorted(dates, reverse=True)

    # Invalid score range rejected
    bad_range = api_client.get(
        "/api/v1/radar/opportunities",
        params={"min_score": 80, "max_score": 20},
    )
    assert bad_range.status_code == 422

    # Inspect detail panel payload for top Hot lead
    top_id = data["items"][0]["company_id"]
    detail_resp = api_client.get(f"/api/v1/radar/opportunities/{top_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["is_mock"] is True
    assert len(detail["categories"]) == 5
    assert len(detail["signals"]) >= 1
    assert len(detail["sources"]) >= 1
    assert detail["formula"]


def test_expired_signal_in_mock_data_contributes_zero_points(api_client: TestClient) -> None:
    api_client.post("/api/v1/radar/seed-mock")
    search_resp = api_client.get("/api/v1/radar/opportunities", params={"search": "CloudLoom"})
    assert search_resp.status_code == 200
    cloud_id = search_resp.json()["items"][0]["company_id"]

    detail = api_client.get(f"/api/v1/radar/opportunities/{cloud_id}").json()
    expired_sigs = [s for s in detail["signals"] if s["expired"]]
    assert len(expired_sigs) == 1
    assert expired_sigs[0]["effective_points"] == 0.0


def test_duplicates_endpoint_flags_riverbend_pair(api_client: TestClient) -> None:
    api_client.post("/api/v1/radar/seed-mock")
    dup_resp = api_client.get("/api/v1/radar/duplicates")
    assert dup_resp.status_code == 200
    body = dup_resp.json()
    assert body["total_pairs"] >= 1
    names = {body["pairs"][0]["company_a_name"], body["pairs"][0]["company_b_name"]}
    assert "Riverbend Solar Tech Pvt Ltd" in names
    assert "Riverbend Solar Tech" in names
    assert len(body["pairs"][0]["reasons"]) >= 2


def test_radar_detail_missing_company_returns_404(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/radar/opportunities/00000000-0000-0000-0000-000000000099")
    assert resp.status_code == 404
