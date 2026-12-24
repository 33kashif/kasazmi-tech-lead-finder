"""Unit tests for the pure-Python deterministic Opportunity Radar scoring engine."""

from datetime import datetime, timedelta, timezone

from app.services.radar.scoring import (
    CATEGORY_CAPS,
    SignalInput,
    calculate_opportunity_score,
    classify_priority,
    compute_freshness_factor,
)

REF_TIME = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)


def _sig(
    category: str,
    code: str,
    base_points: float,
    *,
    confidence: float = 1.0,
    age_days: int = 1,
    expires_in_days: int | None = None,
    is_active: bool = True,
) -> SignalInput:
    detected = REF_TIME - timedelta(days=age_days)
    expires = REF_TIME + timedelta(days=expires_in_days) if expires_in_days is not None else None
    return SignalInput(
        signal_code=code,
        category=category,
        title=f"Test {code}",
        base_points=base_points,
        confidence=confidence,
        detected_at=detected,
        expires_at=expires,
        source_url=f"https://example.com/{code}",
        is_active=is_active,
    )


def test_category_caps_match_project_specification() -> None:
    assert CATEGORY_CAPS == {
        "hiring_dev": 30,
        "no_website": 25,
        "outdated_website": 25,
        "newly_established": 15,
        "growth_signal": 15,
    }


def test_priority_classification_boundaries() -> None:
    assert classify_priority(100) == "hot"
    assert classify_priority(80) == "hot"
    assert classify_priority(79) == "warm"
    assert classify_priority(55) == "warm"
    assert classify_priority(54) == "watch"
    assert classify_priority(0) == "watch"


def test_score_clamped_to_100_even_when_all_categories_maxed() -> None:
    signals = [
        _sig("hiring_dev", "h1", 30),
        _sig("no_website", "n1", 25),
        _sig("outdated_website", "o1", 25),
        _sig("newly_established", "e1", 15),
        _sig("growth_signal", "g1", 15),
    ]
    result = calculate_opportunity_score("Maxed Mock Co", signals, reference_time=REF_TIME)
    # Raw capped sum = 110, final clamped score MUST be 100.
    assert result.raw_capped_sum == 110.0
    assert result.total_score == 100
    assert result.priority_tier == "hot"


def test_single_category_cannot_exceed_its_cap() -> None:
    signals = [
        _sig("hiring_dev", "job1", 25),
        _sig("hiring_dev", "job2", 25),
    ]
    result = calculate_opportunity_score("Multi-Job Mock Co", signals, reference_time=REF_TIME)
    cat = result.category_breakdown["categories"]["hiring_dev"]
    assert cat["uncapped_points"] == 50.0
    assert cat["points"] == 30.0
    assert cat["capped_out"] is True
    assert result.total_score == 30
    assert result.priority_tier == "watch"


def test_confidence_factor_and_clamping() -> None:
    signals = [
        _sig("no_website", "missing", 25, confidence=0.6),
        _sig("growth_signal", "over_conf", 10, confidence=1.8),  # Clamped to 1.0
        _sig("newly_established", "neg_conf", 15, confidence=-0.5),  # Clamped to 0.0
    ]
    result = calculate_opportunity_score("Confidence Co", signals, reference_time=REF_TIME)
    cats = result.category_breakdown["categories"]
    assert cats["no_website"]["points"] == 15.0
    assert cats["growth_signal"]["points"] == 10.0
    assert cats["newly_established"]["points"] == 0.0
    assert result.total_score == 25


def test_freshness_decay_and_expired_signals() -> None:
    fresh, age_fresh, expired_fresh = compute_freshness_factor(
        REF_TIME - timedelta(days=2),
        "hiring_dev",
        reference_time=REF_TIME,
    )
    stale, age_stale, expired_stale = compute_freshness_factor(
        REF_TIME - timedelta(days=120),
        "hiring_dev",
        reference_time=REF_TIME,
    )
    exp_factor, _, is_expired = compute_freshness_factor(
        REF_TIME - timedelta(days=10),
        "hiring_dev",
        expires_at=REF_TIME - timedelta(days=1),
        reference_time=REF_TIME,
    )

    assert (fresh, age_fresh, expired_fresh) == (1.0, 2, False)
    assert (stale, age_stale, expired_stale) == (0.20, 120, False)
    assert (exp_factor, is_expired) == (0.0, True)

    result = calculate_opportunity_score(
        "Old & Expired Co",
        [
            _sig("hiring_dev", "stale_job", 30, age_days=120),  # 30 * 0.20 = 6
            _sig("hiring_dev", "expired_job", 30, age_days=20, expires_in_days=-2),  # 0
        ],
        reference_time=REF_TIME,
    )
    assert result.total_score == 6
    assert "expired signal(s) contributed 0 points" in result.summary_text


def test_empty_signals_and_missing_website_edge_cases() -> None:
    empty_res = calculate_opportunity_score("Quiet Mock Co", [], reference_time=REF_TIME)
    assert empty_res.total_score == 0
    assert empty_res.priority_tier == "watch"
    assert "no verified scoring signals" in empty_res.summary_text

    no_site_res = calculate_opportunity_score(
        "Offline Bakery",
        [_sig("no_website", "no_site", 25, confidence=0.9, age_days=5)],
        reference_time=REF_TIME,
    )
    assert no_site_res.total_score == 22  # round(22.5) = 22 (Python banker's rounding)
    assert "Starter business website" in no_site_res.recommended_service


def test_inactive_signals_are_ignored() -> None:
    result = calculate_opportunity_score(
        "Inactive Signal Co",
        [_sig("hiring_dev", "closed", 30, is_active=False)],
        reference_time=REF_TIME,
    )
    assert result.total_score == 0
    assert result.evaluated_signals == []


def test_unverified_real_signals_award_zero_points() -> None:
    unverified_sig = SignalInput(
        signal_code="osm_website_not_listed",
        category="no_website",
        title="Website not found in OSM listing (unverified)",
        base_points=25.0,
        confidence=0.35,
        detected_at=REF_TIME,
        source_url="https://www.openstreetmap.org/node/123",
        is_active=True,
        is_verified=False,
        is_mock=False,
    )
    result = calculate_opportunity_score(
        "Real OSM Business",
        [unverified_sig],
        reference_time=REF_TIME,
    )
    assert result.total_score == 0
    assert result.priority_tier == "watch"
    assert result.evaluated_signals[0].effective_points == 0.0
    assert "unverified" in result.summary_text.lower()
    assert "insufficient evidence" in result.summary_text.lower()
