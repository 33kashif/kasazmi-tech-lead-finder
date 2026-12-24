"""Optional Playwright & Lighthouse CLI runners with graceful `not_completed` fallback.

IMPORTANT:
- Neither tool is mandatory to run Phase 5.
- Unavailable Lighthouse measurements are NEVER recorded as 0!
- If Playwright is enabled and installed, all subrequests are screened by SSRF policy.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import shutil
import subprocess
from typing import Any

from app.core.ssrf_guard import UnsafeUrlError, validate_public_url

logger = logging.getLogger(__name__)


def run_optional_playwright_check(
    url: str,
    *,
    enabled: bool = False,
    timeout_seconds: float = 15.0,
) -> dict[str, Any]:
    """Run headless Chromium mobile overflow check only if enabled & Playwright installed."""
    if not enabled:
        return {
            "status": "not_completed",
            "reason": "Playwright browser audit disabled in backend/.env (AUDIT_ENABLE_PLAYWRIGHT=false).",
        }

    if importlib.util.find_spec("playwright") is None:
        return {
            "status": "not_completed",
            "reason": "Playwright package is not installed; static HTML mobile check used instead.",
        }

    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 390, "height": 844})
            page = context.new_page()

            def _route_guard(route) -> None:
                try:
                    validate_public_url(route.request.url)
                    route.continue_()
                except UnsafeUrlError:
                    route.abort()

            page.route("**/*", _route_guard)
            page.goto(url, wait_until="domcontentloaded", timeout=int(timeout_seconds * 1000))
            metrics = page.evaluate(
                "() => ({ scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth, resources: performance.getEntriesByType('resource').length })"
            )
            browser.close()

        overflow = bool(metrics["scrollWidth"] > metrics["clientWidth"] + 2)
        return {
            "status": "completed",
            "horizontal_overflow_detected": overflow,
            "mobile_scroll_width": int(metrics["scrollWidth"]),
            "mobile_client_width": int(metrics["clientWidth"]),
            "browser_resource_count": int(metrics["resources"]),
        }
    except Exception as exc:
        logger.warning("Optional Playwright check skipped for %s: %s", url, exc)
        return {
            "status": "not_completed",
            "reason": f"Browser check could not be completed: {type(exc).__name__}.",
        }


def run_optional_lighthouse_check(
    url: str,
    *,
    enabled: bool = True,
    timeout_seconds: float = 45.0,
) -> dict[str, Any]:
    """Run local Lighthouse CLI if installed on PATH; never fakes a 0 score if unavailable."""
    if not enabled:
        return {
            "status": "not_completed",
            "reason": "Lighthouse CLI disabled in backend/.env.",
            "performance_score": None,
        }

    lh_path = shutil.which("lighthouse")
    if not lh_path:
        return {
            "status": "not_completed",
            "reason": "Lighthouse CLI is not installed on this machine; performance score left NULL (not zero).",
            "performance_score": None,
        }

    try:
        # Re-validate target immediately before invoking external CLI.
        validate_public_url(url)
        proc = subprocess.run(
            [
                lh_path,
                url,
                "--quiet",
                "--output=json",
                "--only-categories=performance,seo,accessibility,best-practices",
                "--chrome-flags=--headless --no-sandbox",
            ],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {
                "status": "not_completed",
                "reason": "Lighthouse CLI exited without a JSON report.",
                "performance_score": None,
            }
        report = json.loads(proc.stdout)
        cats = report.get("categories", {})

        def _pct(name: str) -> int | None:
            raw = cats.get(name, {}).get("score")
            return int(round(float(raw) * 100)) if isinstance(raw, (int, float)) else None

        return {
            "status": "completed",
            "performance_score": _pct("performance"),
            "seo_score": _pct("seo"),
            "accessibility_score": _pct("accessibility"),
            "best_practices_score": _pct("best-practices"),
        }
    except Exception as exc:
        logger.warning("Optional Lighthouse check could not complete for %s: %s", url, exc)
        return {
            "status": "not_completed",
            "reason": f"Lighthouse check could not be completed: {type(exc).__name__}.",
            "performance_score": None,
        }
