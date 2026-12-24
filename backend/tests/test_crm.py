"""Phase 8 automated tests: CRM dashboard KPIs/charts, lead CRUD & Radar import,
10-stage pipeline, follow-ups, notes, communication timeline, template email generator,
Ollama Phase 9 stub, consent/manual-sent guardrails, and .txt/.eml exports."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import (
    BusinessContact,
    Company,
    ContactSource,
    CrmLead,
    OpportunityScore,
    PublicOpportunity,
    WebsiteAudit,
)
from app.db.models.crm import CRM_PIPELINE_STAGES
from app.db.repositories.company_repo import normalize_company_name
from app.services.outreach.exporter import render_draft_as_eml, render_draft_as_txt
from app.services.outreach.provider import DraftContext, OllamaDraftProviderStub
from app.services.outreach.templates import TEMPLATE_CATALOG, TemplateOutreachProvider


def test_all_eight_templates_evidence_vs_general_fallback() -> None:
    provider = TemplateOutreachProvider()
    assert len(TEMPLATE_CATALOG) == 8

    rich_ctx = DraftContext(
        company_name="Oasis Clean LLC",
        industry="Cleaning",
        city="Dubai",
        country="UAE",
        website_url="https://oasisclean.ae",
        website_observations=["Site currently loads over plain HTTP without HTTPS."],
        public_requirements=["Hiring WordPress Developer (source: Public Board)"],
        source_urls=["https://oasisclean.ae"],
    )
    for tpl in TEMPLATE_CATALOG:
        draft = provider.generate(tpl.key, rich_ctx)
        assert draft.generator_type == "template"
        assert "Oasis Clean LLC" in draft.subject or "Oasis Clean LLC" in draft.body
        assert draft.personalization_mode == "evidence_grounded"
        assert draft.warnings == []

    # General fallback when no verified audit/hiring evidence exists (never invents facts).
    bare_ctx = DraftContext(company_name="Plain Corp")
    gen = provider.generate("website_development", bare_ctx)
    assert gen.personalization_mode == "general"
    assert len(gen.warnings) == 1
    assert "Plain Corp" in gen.body
    assert "HTTPS" not in gen.body  # Did NOT fabricate an SSL issue!

    # Phase 9 Ollama stub requires no API key and cleanly signals Phase 9.
    stub = OllamaDraftProviderStub()
    assert stub.is_available() is False
    try:
        stub.generate("website_development", bare_ctx)
    except NotImplementedError as exc:
        assert "Phase 9" in str(exc)
    else:
        raise AssertionError("Expected NotImplementedError from Ollama stub")


def test_exporters_produce_txt_and_unsent_eml() -> None:
    txt = render_draft_as_txt(
        company_name="Desert Logistics",
        recipient_address="sales@desertlogistics.ae",
        subject="Website redesign ideas",
        body="Hello team,\nWe can help.",
        version_number=2,
        approval_status="approved",
    )
    assert "Draft Version: v2" in txt
    assert "Local draft only" in txt

    eml = render_draft_as_eml(
        recipient_address="sales@desertlogistics.ae",
        subject="Website redesign ideas",
        body="Hello team,\nWe can help.",
    )
    decoded = eml.decode("utf-8")
    assert "X-Unsent: 1" in decoded
    assert "To: sales@desertlogistics.ae" in decoded
    assert "Subject: Website redesign ideas" in decoded


def test_crm_end_to_end_pipeline_import_drafts_followups_and_dashboard(
    api_client: TestClient,
    db_session: Session,
) -> None:
    # Seed a REAL discovered company with score, audit issue, public opportunity & Phase 7 contact.
    company = Company(
        legal_name="Apex Security Dubai",
        normalized_name=normalize_company_name("Apex Security Dubai"),
        industry="Security",
        country="UAE",
        city="Dubai",
        website_url="http://apexsec.ae",
        website_domain="apexsec.ae",
        is_mock=False,
    )
    db_session.add(company)
    db_session.flush()

    db_session.add(
        OpportunityScore(
            company_id=company.id,
            total_score=84,
            priority_tier="hot",
            category_breakdown={"hiring_dev": 25},
            summary_text="Strong verified signals: HTTP site + hiring web developer.",
            is_mock=False,
        )
    )
    db_session.add(
        WebsiteAudit(
            company_id=company.id,
            audited_url="http://apexsec.ae",
            audit_status="completed",
            has_https=False,
            mobile_friendly=False,
            broken_links_count=2,
            issues_json=[
                {"status": "confirmed_issue", "title": "Website is not served over HTTPS"}
            ],
            source_url="http://apexsec.ae",
            is_mock=False,
        )
    )
    db_session.add(
        PublicOpportunity(
            company_id=company.id,
            company_name=company.legal_name,
            opportunity_type="developer_hiring",
            title="Full-Stack Web Developer",
            short_description="Hiring dev",
            classification_reason="Matched developer hiring",
            source_name="Public Job Board",
            source_type="job_feed",
            source_url="https://jobs.example.org/apex-1",
            country="UAE",
            city="Dubai",
            verification_status="confirmed_evidence",
            is_mock=False,
        )
    )
    contact = BusinessContact(
        company_id=company.id,
        contact_type="sales_email",
        contact_value="sales@apexsec.ae",
        normalized_value="sales@apexsec.ae",
        verification_status="domain_verified",
        confidence_level="high",
        is_preferred=True,
        is_mock=False,
    )
    db_session.add(contact)
    db_session.flush()
    db_session.add(
        ContactSource(
            contact_id=contact.id,
            source_type="official_website",
            source_url="http://apexsec.ae/contact",
        )
    )
    db_session.commit()

    # Importable companies endpoint includes Apex Security Dubai.
    imp_list = api_client.get("/api/v1/crm/importable-companies?data_type=real")
    assert imp_list.status_code == 200
    assert imp_list.json()["total"] == 1

    # Import from Radar + duplicate skip verification.
    imp_res = api_client.post(
        "/api/v1/crm/leads/import",
        json={"company_ids": [company.id, company.id], "lead_source": "radar"},
    )
    assert imp_res.status_code == 200
    assert imp_res.json()["imported_count"] == 1
    lead_id = imp_res.json()["imported_lead_ids"][0]

    imp_dup = api_client.post(
        "/api/v1/crm/leads/import",
        json={"company_ids": [company.id], "lead_source": "radar"},
    )
    assert imp_dup.json()["imported_count"] == 0
    assert imp_dup.json()["skipped_duplicate_count"] == 1

    # Verify imported enrichment fields.
    detail = api_client.get(f"/api/v1/crm/leads/{lead_id}").json()
    assert detail["business_email"] == "sales@apexsec.ae"
    assert detail["contact_source"] == "http://apexsec.ae/contact"
    assert detail["opportunity_score"] == 84
    assert len(detail["available_facts"]["website_observations"]) >= 1
    assert len(detail["available_facts"]["public_requirements"]) == 1

    # Manual lead creation + 409 duplicate check.
    manual_res = api_client.post(
        "/api/v1/crm/leads",
        json={
            "company_name": "Emirates Build Co",
            "industry": "Construction",
            "country": "UAE",
            "city": "Abu Dhabi",
            "business_email": "info@emiratesbuild.ae",
            "priority": "high",
            "tags": ["Abu Dhabi", "redesign", "Redesign"],  # deduped tag!
            "is_mock": False,
        },
    )
    assert manual_res.status_code == 201
    manual_id = manual_res.json()["id"]
    assert manual_res.json()["tags"] == ["Abu Dhabi", "redesign"]

    dup_manual = api_client.post(
        "/api/v1/crm/leads",
        json={"company_name": "Emirates Build Co", "country": "UAE", "city": "Abu Dhabi"},
    )
    assert dup_manual.status_code == 409

    # Walk all 10 sales pipeline stages and confirm status history + company.crm_stage safety.
    for st in CRM_PIPELINE_STAGES[1:]:
        r = api_client.patch(
            f"/api/v1/crm/leads/{manual_id}/status",
            json={"status": st, "note": f"Moved to {st}", "lost_reason": "Budget freeze" if st == "lost" else None},
        )
        assert r.status_code == 200
        assert r.json()["status"] == st

    # Move Apex to 'converted' so dashboard conversion_rate == 50.0%
    api_client.patch(f"/api/v1/crm/leads/{lead_id}/status", json={"status": "converted"})

    # Add note
    n_res = api_client.post(f"/api/v1/crm/leads/{lead_id}/notes", json={"content": "Requested scope PDF."})
    assert n_res.status_code == 201

    # Schedule overdue & upcoming follow-ups, then complete overdue.
    now = datetime.now(timezone.utc)
    t_overdue = api_client.post(
        f"/api/v1/crm/leads/{lead_id}/follow-ups",
        json={"title": "Overdue call", "due_at": (now - timedelta(days=1)).isoformat()},
    )
    assert t_overdue.status_code == 201
    t_upcoming = api_client.post(
        f"/api/v1/crm/leads/{lead_id}/follow-ups",
        json={"title": "Next check-in", "due_at": (now + timedelta(days=2)).isoformat()},
    )
    assert t_upcoming.status_code == 201

    fu_list = api_client.get("/api/v1/crm/follow-ups").json()
    assert len(fu_list["overdue"]) == 1
    assert len(fu_list["upcoming"]) == 1

    # Generate evidence-grounded draft & save version v1, then manual save v2.
    gen_res = api_client.post(
        f"/api/v1/crm/leads/{lead_id}/drafts/generate",
        json={"template_key": "website_redesign", "save": True},
    )
    assert gen_res.status_code == 200
    assert gen_res.json()["personalization_mode"] == "evidence_grounded"
    assert "HTTPS" in gen_res.json()["body"]
    draft_v1_id = gen_res.json()["saved_draft"]["id"]
    assert gen_res.json()["saved_draft"]["version_number"] == 1

    save_v2 = api_client.post(
        f"/api/v1/crm/leads/{lead_id}/drafts",
        json={
            "template_key": "proposal_follow_up",
            "subject": "Follow-up on website scope",
            "body": "Hello Apex team, checking in on our scope.",
        },
    )
    assert save_v2.status_code == 201
    assert save_v2.json()["version_number"] == 2

    # Consent guardrail: approve without consent_verified -> 422!
    bad_approve = api_client.patch(
        f"/api/v1/crm/drafts/{draft_v1_id}",
        json={"approval_status": "approved", "consent_verified": False},
    )
    assert bad_approve.status_code == 422

    ok_approve = api_client.patch(
        f"/api/v1/crm/drafts/{draft_v1_id}",
        json={"approval_status": "approved", "consent_verified": True},
    )
    assert ok_approve.status_code == 200
    assert ok_approve.json()["approval_status"] == "approved"

    # Manual-sent confirmation guardrail: confirm_manually_sent=false -> 422!
    bad_send = api_client.post(
        f"/api/v1/crm/drafts/{draft_v1_id}/mark-sent",
        json={"confirm_manually_sent": False},
    )
    assert bad_send.status_code == 422

    ok_send = api_client.post(
        f"/api/v1/crm/drafts/{draft_v1_id}/mark-sent",
        json={"confirm_manually_sent": True, "sent_note": "Sent via Gmail", "advance_status_to": "none"},
    )
    assert ok_send.status_code == 200
    assert ok_send.json()["marked_sent_at"] is not None

    # Export endpoints (.txt & .eml)
    txt_exp = api_client.get(f"/api/v1/crm/drafts/{draft_v1_id}/export?format=txt")
    assert txt_exp.status_code == 200
    assert "text/plain" in txt_exp.headers["content-type"]
    eml_exp = api_client.get(f"/api/v1/crm/drafts/{draft_v1_id}/export?format=eml")
    assert eml_exp.status_code == 200
    assert "X-Unsent: 1" in eml_exp.text

    # Complete overdue follow-up & verify dashboard live stats/charts.
    api_client.patch(f"/api/v1/crm/follow-ups/{t_overdue.json()['id']}", json={"status": "completed"})

    dash = api_client.get("/api/v1/crm/dashboard?data_type=real").json()
    assert dash["total_leads"] == 2
    assert dash["converted_clients"] == 1
    assert dash["lost_opportunities"] == 1
    assert dash["conversion_rate"] == 50.0
    assert dash["follow_ups_due"] == 1
    assert len(dash["leads_by_status"]) == 10
    assert len(dash["leads_by_industry"]) == 2
    assert len(dash["leads_by_country"]) == 1
    assert len(dash["monthly_discovery"]) >= 1

    # Verify full timeline contains key events.
    full = api_client.get(f"/api/v1/crm/leads/{lead_id}").json()
    ev_types = {e["event_type"] for e in full["communication_events"]}
    assert {
        "lead_created",
        "deal_converted",
        "note_added",
        "follow_up_scheduled",
        "follow_up_completed",
        "draft_created",
        "email_sent_manual",
    }.issubset(ev_types)

    # Safe archive excludes lead from default list; permanent delete removes record.
    arch_res = api_client.delete(f"/api/v1/crm/leads/{manual_id}")
    assert arch_res.status_code == 200
    assert api_client.get("/api/v1/crm/leads").json()["total"] == 1
    assert api_client.get("/api/v1/crm/leads?include_archived=true").json()["total"] == 2

    del_res = api_client.delete(f"/api/v1/crm/leads/{manual_id}?permanent=true")
    assert del_res.status_code == 200
    assert db_session.get(CrmLead, manual_id) is None

    # 404 checks
    assert api_client.get("/api/v1/crm/leads/does-not-exist").status_code == 404
    assert api_client.get("/api/v1/crm/templates").status_code == 200
