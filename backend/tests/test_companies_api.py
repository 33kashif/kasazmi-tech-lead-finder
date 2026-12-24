"""API tests for Company CRUD endpoints using an isolated temporary SQLite DB."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditLog


def test_create_retrieve_list_and_update_company(
    api_client: TestClient,
    db_session: Session,
) -> None:
    # 1. Create
    create_payload = {
        "legal_name": "Northstar Mock Studio",
        "industry": "Web Design",
        "country": "India",
        "city": "Bengaluru",
        "website_url": "https://www.example.com/about",
        "website_status": "active",
        "public_contact_email": "hello@example.com",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "is_mock": True,
    }
    create_resp = api_client.post("/api/v1/companies", json=create_payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    company_id = created["id"]
    assert created["normalized_name"] == "northstar mock studio"
    assert created["website_domain"] == "example.com"
    assert created["is_mock"] is True
    assert created["crm_stage"] == "new"
    assert created["created_at"]
    assert created["updated_at"]

    # 2. Retrieve by ID
    get_resp = api_client.get(f"/api/v1/companies/{company_id}")
    assert get_resp.status_code == 200
    detail = get_resp.json()
    assert detail["id"] == company_id
    assert detail["sources_count"] == 0
    assert detail["audits_count"] == 0
    assert detail["signals_count"] == 0
    assert detail["scores_count"] == 0
    assert detail["drafts_count"] == 0

    # 3. List with filters
    list_resp = api_client.get(
        "/api/v1/companies",
        params={"search": "northstar", "city": "bengaluru", "is_mock": True},
    )
    assert list_resp.status_code == 200
    listed = list_resp.json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == company_id

    # 4. Partial Update
    patch_resp = api_client.patch(
        f"/api/v1/companies/{company_id}",
        json={
            "crm_stage": "qualified",
            "notes": "Mock record updated during Phase 2 test.",
            "website_url": "https://example.org",
        },
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["crm_stage"] == "qualified"
    assert updated["website_domain"] == "example.org"
    assert updated["notes"] == "Mock record updated during Phase 2 test."

    # 5. Verify atomic audit logs recorded both create and update
    logs = list(
        db_session.scalars(
            select(AuditLog)
            .where(AuditLog.entity_id == company_id)
            .order_by(AuditLog.created_at.asc())
        ).all()
    )
    assert [log.action for log in logs] == ["company.created", "company.updated"]


def test_duplicate_company_returns_409_conflict(api_client: TestClient) -> None:
    payload = {
        "legal_name": "Duplicate Test Cafe",
        "country": "India",
        "city": "Jaipur",
        "is_mock": True,
    }
    assert api_client.post("/api/v1/companies", json=payload).status_code == 201
    dup_resp = api_client.post(
        "/api/v1/companies",
        json={
            "legal_name": "Duplicate   Test Cafe!",
            "country": "India",
            "city": "Jaipur",
            "is_mock": True,
        },
    )
    assert dup_resp.status_code == 409


def test_missing_company_returns_404(api_client: TestClient) -> None:
    missing_id = "00000000-0000-0000-0000-000000000099"
    assert api_client.get(f"/api/v1/companies/{missing_id}").status_code == 404
    assert (
        api_client.patch(f"/api/v1/companies/{missing_id}", json={"crm_stage": "reviewing"}).status_code
        == 404
    )


def test_update_conflict_returns_409(api_client: TestClient) -> None:
    first = api_client.post(
        "/api/v1/companies",
        json={"legal_name": "Alpha Mock Co", "country": "India", "city": "Pune", "is_mock": True},
    ).json()
    second = api_client.post(
        "/api/v1/companies",
        json={"legal_name": "Beta Mock Co", "country": "India", "city": "Pune", "is_mock": True},
    ).json()
    assert first["id"] != second["id"]

    conflict = api_client.patch(
        f"/api/v1/companies/{second['id']}",
        json={"legal_name": "Alpha Mock Co"},
    )
    assert conflict.status_code == 409


def test_validation_rejects_bad_inputs(api_client: TestClient) -> None:
    assert api_client.post("/api/v1/companies", json={"legal_name": "   "}).status_code == 422
    assert (
        api_client.post(
            "/api/v1/companies",
            json={"legal_name": "Bad URL Co", "website_url": "javascript:alert(1)"},
        ).status_code
        == 422
    )
    assert (
        api_client.post(
            "/api/v1/companies",
            json={"legal_name": "Bad Email Co", "public_contact_email": "not-an-email"},
        ).status_code
        == 422
    )
    assert (
        api_client.post(
            "/api/v1/companies",
            json={"legal_name": "Bad Lat Co", "latitude": 120.0},
        ).status_code
        == 422
    )


def test_pagination_and_empty_filter_results(api_client: TestClient) -> None:
    for idx in range(3):
        resp = api_client.post(
            "/api/v1/companies",
            json={
                "legal_name": f"Paginated Mock {idx}",
                "country": "India",
                "city": "Chennai",
                "is_mock": True,
            },
        )
        assert resp.status_code == 201

    page_1 = api_client.get("/api/v1/companies", params={"city": "Chennai", "limit": 2, "offset": 0})
    assert page_1.status_code == 200
    body = page_1.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert body["limit"] == 2
    assert body["offset"] == 0

    empty = api_client.get("/api/v1/companies", params={"city": "NonexistentCity"})
    assert empty.status_code == 200
    assert empty.json()["total"] == 0
    assert empty.json()["items"] == []


def test_health_endpoint_checks_database_connection(api_client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr("app.api.v1.health.check_database_connection", lambda: True)
    ok_resp = api_client.get("/api/v1/health")
    assert ok_resp.status_code == 200
    assert "connected" in ok_resp.json()["database_status"]

    monkeypatch.setattr("app.api.v1.health.check_database_connection", lambda: False)
    down_resp = api_client.get("/api/v1/health")
    assert down_resp.status_code == 200
    assert "unreachable" in down_resp.json()["database_status"]
