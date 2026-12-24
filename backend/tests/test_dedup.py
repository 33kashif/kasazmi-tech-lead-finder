"""Unit tests for conservative, explainable duplicate detection."""

from app.services.dedup import (
    CompanyFingerprint,
    evaluate_duplicate_pair,
    find_duplicate_pairs,
    normalize_phone,
    strip_legal_suffixes,
)


def test_normalization_helpers() -> None:
    assert strip_legal_suffixes("Riverbend Solar Tech Pvt. Ltd.") == "riverbend solar tech"
    assert strip_legal_suffixes("Northstar, LLC") == "northstar"
    assert normalize_phone("+91 20 5550-8899") == "2055508899"
    assert normalize_phone("020-5550-8899") == "2055508899"
    assert normalize_phone("12345") is None


def test_exact_domain_and_legal_suffix_duplicate_detected() -> None:
    a = CompanyFingerprint(
        id="a",
        legal_name="Riverbend Solar Tech Pvt Ltd",
        country="India",
        city="Pune",
        website_domain="riverbendsolar.example",
        public_phone="+91 20 5550 8899",
        is_mock=True,
    )
    b = CompanyFingerprint(
        id="b",
        legal_name="Riverbend Solar Tech",
        country="India",
        city="Pune",
        website_url="https://www.riverbendsolar.example/home",
        public_phone="020-5550-8899",
        is_mock=True,
    )
    match = evaluate_duplicate_pair(a, b)
    assert match is not None
    assert match.confidence >= 0.95
    assert match.recommended_action == "merge_candidate"
    assert any("domain" in reason.lower() for reason in match.reasons)
    assert any("phone" in reason.lower() for reason in match.reasons)


def test_exact_osm_id_match_detected() -> None:
    a = CompanyFingerprint(id="1", legal_name="Sample Clinic", osm_id="node/12345")
    b = CompanyFingerprint(id="2", legal_name="Sample Dental Clinic", osm_id="node/12345")
    match = evaluate_duplicate_pair(a, b)
    assert match is not None
    assert match.match_type == "exact_osm_id"
    assert match.confidence == 1.0


def test_fuzzy_name_in_same_city_flagged_for_review() -> None:
    a = CompanyFingerprint(id="1", legal_name="Harborlight Dental Studio", country="India", city="Bengaluru")
    b = CompanyFingerprint(id="2", legal_name="Harborlite Dental Studio", country="India", city="Bengaluru")
    match = evaluate_duplicate_pair(a, b)
    assert match is not None
    assert match.match_type == "fuzzy_name_location"
    assert any("similar names" in r.lower() for r in match.reasons)


def test_unrelated_companies_are_not_flagged_even_on_shared_domains() -> None:
    a = CompanyFingerprint(
        id="1",
        legal_name="Meadowlark Bakery",
        country="USA",
        city="Austin",
        website_domain="facebook.com",
    )
    b = CompanyFingerprint(
        id="2",
        legal_name="Ironclad Auto Repair",
        country="USA",
        city="Austin",
        website_domain="facebook.com",
    )
    assert evaluate_duplicate_pair(a, b) is None


def test_unrelated_franchises_same_city_different_names_not_merged() -> None:
    a = CompanyFingerprint(id="1", legal_name="Sunrise Dental Care", country="India", city="Pune")
    b = CompanyFingerprint(id="2", legal_name="Apex Dental Solutions", country="India", city="Pune")
    assert evaluate_duplicate_pair(a, b) is None


def test_find_duplicate_pairs_returns_only_flagged_pairs() -> None:
    items = [
        CompanyFingerprint(id="1", legal_name="Alpha Studio", country="UK", city="London", website_domain="alpha.example"),
        CompanyFingerprint(id="2", legal_name="Alpha Studio Ltd", country="UK", city="London", website_domain="alpha.example"),
        CompanyFingerprint(id="3", legal_name="Omega Logistics", country="UK", city="London", website_domain="omega.example"),
    ]
    pairs = find_duplicate_pairs(items)
    assert len(pairs) == 1
    assert {pairs[0].company_a_id, pairs[0].company_b_id} == {"1", "2"}
