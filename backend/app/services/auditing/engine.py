"""Modular, SSRF-safe website auditing orchestrator (HTTPX + BeautifulSoup + TLS + optional browser/Lighthouse)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import time
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.core.config import get_settings
from app.core.ssrf_guard import (
    ALLOWED_DEFAULT_PORTS,
    ResolverFn,
    UnsafeUrlError,
    default_dns_resolver,
    is_executable_url_or_type,
    validate_public_url,
)
from app.services.auditing.html_analyzer import analyze_html
from app.services.auditing.optional_runners import (
    run_optional_lighthouse_check,
    run_optional_playwright_check,
)
from app.services.auditing.tls_checker import check_tls_certificate

logger = logging.getLogger(__name__)

_SECURITY_HEADERS = (
    ("strict-transport-security", "HSTS (Strict-Transport-Security)", "Enforces HTTPS connections."),
    ("content-security-policy", "Content-Security-Policy (CSP)", "Reduces XSS and injection risk."),
    ("x-frame-options", "X-Frame-Options", "Helps protect against clickjacking."),
    ("x-content-type-options", "X-Content-Type-Options", "Prevents MIME-type sniffing."),
    ("referrer-policy", "Referrer-Policy", "Controls referrer URL leakage."),
    ("permissions-policy", "Permissions-Policy", "Restricts browser APIs."),
)


@dataclass
class SafeFetchResult:
    """Result of fetching a URL with manual SSRF-validated redirects and size caps."""

    final_url: str
    status_code: int
    headers: dict[str, str]
    body_bytes: bytes
    redirect_chain: list[dict[str, Any]]
    response_time_ms: int
    resolved_ip: str
    hostname: str
    port: int
    scheme: str


def _safe_stream_get(
    url: str,
    *,
    client: httpx.Client,
    user_agent: str,
    max_bytes: int,
    max_redirects: int,
    resolver: ResolverFn,
    allowed_ports: frozenset[int],
    allow_private_ips: bool,
) -> SafeFetchResult:
    """Perform a GET request manually validating EVERY redirect hop against SSRF rules."""
    current_url = url
    redirects: list[dict[str, Any]] = []
    start = time.perf_counter()

    for hop in range(max_redirects + 1):
        target = validate_public_url(
            current_url,
            resolver=resolver,
            allowed_ports=allowed_ports,
            allow_private_ips=allow_private_ips,
        )
        if is_executable_url_or_type(target.url, None):
            raise UnsafeUrlError("Blocked executable or archive file URL.")

        with client.stream(
            "GET",
            target.url,
            headers={"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml,text/plain,*/*;q=0.5"},
            follow_redirects=False,
        ) as response:
            status_code = response.status_code
            headers_lower = {k.lower(): v for k, v in response.headers.items()}

            if status_code in {301, 302, 303, 307, 308}:
                location = headers_lower.get("location")
                if not location:
                    elapsed_ms = int((time.perf_counter() - start) * 1000)
                    return SafeFetchResult(
                        final_url=target.url,
                        status_code=status_code,
                        headers=headers_lower,
                        body_bytes=b"",
                        redirect_chain=redirects,
                        response_time_ms=elapsed_ms,
                        resolved_ip=target.resolved_ips[0],
                        hostname=target.hostname,
                        port=target.port,
                        scheme=target.scheme,
                    )
                next_url = urljoin(target.url, location)
                # Validate next hop immediately so unsafe redirects are never requested.
                validate_public_url(
                    next_url,
                    resolver=resolver,
                    allowed_ports=allowed_ports,
                    allow_private_ips=allow_private_ips,
                )
                redirects.append({"from": target.url, "to": next_url, "status": status_code})
                if hop >= max_redirects:
                    raise UnsafeUrlError(f"Too many redirects (exceeded limit of {max_redirects}).")
                current_url = next_url
                continue

            content_type = headers_lower.get("content-type", "")
            if is_executable_url_or_type(target.url, content_type):
                raise UnsafeUrlError(
                    f"Blocked non-webpage executable/binary content type ({content_type})."
                )

            chunks: list[bytes] = []
            total_read = 0
            for chunk in response.iter_bytes():
                if not chunk:
                    continue
                remaining = max_bytes - total_read
                if remaining <= 0:
                    break
                chunks.append(chunk[:remaining])
                total_read += min(len(chunk), remaining)

            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return SafeFetchResult(
                final_url=target.url,
                status_code=status_code,
                headers=headers_lower,
                body_bytes=b"".join(chunks),
                redirect_chain=redirects,
                response_time_ms=elapsed_ms,
                resolved_ip=target.resolved_ips[0],
                hostname=target.hostname,
                port=target.port,
                scheme=target.scheme,
            )

    raise UnsafeUrlError("Redirect validation loop terminated unexpectedly.")


def _check_robots_txt(
    base_url: str,
    *,
    client: httpx.Client,
    user_agent: str,
    resolver: ResolverFn,
    allowed_ports: frozenset[int],
    allow_private_ips: bool,
) -> tuple[bool, bool | None]:
    """Return `(robots_allowed, sitemap_hint_from_robots)` respectfully."""
    parsed = urlparse(base_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        res = _safe_stream_get(
            robots_url,
            client=client,
            user_agent=user_agent,
            max_bytes=100_000,
            max_redirects=2,
            resolver=resolver,
            allowed_ports=allowed_ports,
            allow_private_ips=allow_private_ips,
        )
    except Exception:
        # If robots.txt cannot be fetched, assume allowed for single homepage check.
        return True, None

    if res.status_code != 200 or not res.body_bytes:
        return True, None

    text = res.body_bytes.decode("utf-8", errors="replace")
    parser = RobotFileParser()
    parser.parse(text.splitlines())
    allowed = parser.can_fetch(user_agent, base_url) and parser.can_fetch("*", base_url)
    sitemap_mentioned = "sitemap:" in text.lower()
    return allowed, sitemap_mentioned


def _check_sitemap_xml(
    base_url: str,
    *,
    client: httpx.Client,
    user_agent: str,
    resolver: ResolverFn,
    allowed_ports: frozenset[int],
    allow_private_ips: bool,
) -> tuple[bool | None, str | None]:
    parsed = urlparse(base_url)
    sitemap_url = f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
    try:
        res = _safe_stream_get(
            sitemap_url,
            client=client,
            user_agent=user_agent,
            max_bytes=60_000,
            max_redirects=2,
            resolver=resolver,
            allowed_ports=allowed_ports,
            allow_private_ips=allow_private_ips,
        )
        if res.status_code == 200 and (
            b"<urlset" in res.body_bytes.lower()
            or b"<sitemapindex" in res.body_bytes.lower()
        ):
            return True, sitemap_url
        if res.status_code in {404, 410}:
            return False, None
        return None, None
    except Exception:
        return None, None


def _compute_subscores_and_health(
    *,
    has_https: bool,
    ssl_valid: bool | None,
    mixed_content_count: int,
    missing_security_headers: int,
    seo: dict[str, Any],
    sitemap_found: bool | None,
    mobile: dict[str, Any],
    broken_links_count: int,
    http_status: int,
    response_time_ms: int,
    lighthouse_perf: int | None,
    has_html_lang: bool,
    inputs_missing_label: int,
) -> tuple[int, int, int, int, int | None]:
    """Compute explainable SEO, Mobile, Accessibility, Best-Practices, and Overall Health scores.

    NOTE: Unavailable Lighthouse performance stays `None` (never forced to 0).
    """
    # --- SEO (0-100) ---
    seo_score = 100
    if not seo["title"]:
        seo_score -= 25
    elif seo["title_length"] < 15 or seo["title_length"] > 70:
        seo_score -= 8
    if not seo["meta_description"]:
        seo_score -= 20
    elif seo["meta_description_length"] < 50 or seo["meta_description_length"] > 170:
        seo_score -= 6
    if seo["h1_count"] == 0:
        seo_score -= 15
    elif seo["h1_count"] > 1:
        seo_score -= 5
    if seo["images_missing_alt"] > 0:
        seo_score -= min(15, seo["images_missing_alt"] * 5)
    if not seo["canonical_url"]:
        seo_score -= 8
    if seo["noindex"]:
        seo_score -= 20
    if sitemap_found is False:
        seo_score -= 8
    seo_score = max(0, min(100, seo_score))

    # --- Mobile (0-100) ---
    mobile_score = 100
    if not mobile["viewport_present"]:
        mobile_score -= 50
    elif not mobile["has_device_width"]:
        mobile_score -= 25
    if mobile["horizontal_overflow_detected"] is True:
        mobile_score -= 30
    if mobile["fixed_width_elements"]:
        mobile_score -= 15
    mobile_score = max(0, min(100, mobile_score))

    # --- Accessibility Basics (0-100) ---
    a11y_score = 100
    if not has_html_lang:
        a11y_score -= 15
    if seo["images_missing_alt"] > 0:
        a11y_score -= min(30, seo["images_missing_alt"] * 6)
    if inputs_missing_label > 0:
        a11y_score -= min(25, inputs_missing_label * 8)
    a11y_score = max(0, min(100, a11y_score))

    # --- Best Practices / Technical Security (0-100) ---
    bp_score = 100
    if http_status >= 400:
        bp_score -= 40
    if not has_https:
        bp_score -= 35
    elif ssl_valid is False:
        bp_score -= 35
    if mixed_content_count > 0:
        bp_score -= min(20, mixed_content_count * 10)
    if missing_security_headers > 0:
        bp_score -= min(20, missing_security_headers * 3)
    if broken_links_count > 0:
        bp_score -= min(25, broken_links_count * 8)
    bp_score = max(0, min(100, bp_score))

    # --- Overall Website Health (0-100) ---
    # Weighted strictly across AVAILABLE measurements (never treats missing Lighthouse as 0).
    weighted_parts: list[tuple[int, float]] = [
        (seo_score, 0.25),
        (mobile_score, 0.25),
        (bp_score, 0.30),
        (a11y_score, 0.10),
    ]
    if lighthouse_perf is not None:
        weighted_parts.append((lighthouse_perf, 0.25))
    else:
        # Honest fallback only for HTTP latency proxy if extreme (>3s).
        latency_penalty = 0
        if response_time_ms > 5000:
            latency_penalty = 20
        elif response_time_ms > 3000:
            latency_penalty = 10
        weighted_parts[2] = (max(0, bp_score - latency_penalty), 0.30)

    total_weight = sum(w for _, w in weighted_parts)
    overall = int(round(sum(score * w for score, w in weighted_parts) / total_weight))
    return (
        max(0, min(100, overall)),
        seo_score,
        mobile_score,
        a11y_score,
        lighthouse_perf,
    )


def run_website_audit(
    raw_url: str,
    *,
    http_client: httpx.Client | None = None,
    resolver: ResolverFn = default_dns_resolver,
    allowed_ports: frozenset[int] = ALLOWED_DEFAULT_PORTS,
    allow_private_ips: bool = False,
    enable_playwright: bool | None = None,
    enable_lighthouse: bool | None = None,
) -> dict[str, Any]:
    """Execute a safe, evidence-backed website audit and return structured findings."""
    settings = get_settings()
    start_total = time.perf_counter()
    audited_at = datetime.now(timezone.utc)
    user_agent = settings.audit_user_agent
    pw_enabled = settings.audit_enable_playwright if enable_playwright is None else enable_playwright
    lh_enabled = settings.audit_enable_lighthouse if enable_lighthouse is None else enable_lighthouse

    issues: list[dict[str, Any]] = []
    recommendations: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []

    def add_issue(
        code: str,
        category: str,
        severity: str,
        confidence_type: str,
        title: str,
        evidence: str,
        recommendation: str,
    ) -> None:
        issues.append(
            {
                "code": code,
                "category": category,
                "severity": severity,
                "status": confidence_type,  # 'confirmed_issue' | 'potential_issue'
                "title": title,
                "evidence": evidence,
                "recommendation": recommendation,
            }
        )
        recommendations.append(
            {
                "priority": severity,
                "category": category,
                "title": title,
                "action": recommendation,
            }
        )

    # 1. Pre-flight SSRF validation before any connection.
    try:
        initial_target = validate_public_url(
            raw_url,
            resolver=resolver,
            allowed_ports=allowed_ports,
            allow_private_ips=allow_private_ips,
        )
    except UnsafeUrlError as exc:
        duration_ms = int((time.perf_counter() - start_total) * 1000)
        return {
            "audited_url": raw_url.strip(),
            "final_url": None,
            "audit_engine": "composite",
            "audit_status": "blocked",
            "is_reachable": False,
            "http_status": None,
            "redirect_count": 0,
            "response_time_ms": None,
            "page_size_bytes": None,
            "resource_count": None,
            "has_https": None,
            "ssl_valid": None,
            "ssl_expires_at": None,
            "mobile_friendly": None,
            "robots_allowed": None,
            "sitemap_found": None,
            "overall_health_score": None,
            "mobile_score": None,
            "performance_score": None,
            "seo_score": None,
            "accessibility_score": None,
            "best_practices_score": None,
            "broken_links_count": 0,
            "detected_tech": [],
            "issues_json": [
                {
                    "code": "ssrf_blocked",
                    "category": "security",
                    "severity": "high",
                    "status": "not_completed",
                    "title": "Audit blocked by safety policy",
                    "evidence": str(exc),
                    "recommendation": "Use a valid publicly accessible http:// or https:// business website URL.",
                }
            ],
            "security_json": {"blocked_reason": str(exc)},
            "seo_json": None,
            "mobile_json": None,
            "performance_json": {"status": "not_completed"},
            "recommendations_json": [],
            "checks_summary_json": [
                {"check": "ssrf_safety_validation", "status": "not_completed", "detail": str(exc)}
            ],
            "duration_ms": duration_ms,
            "error_message": str(exc),
            "audited_at": audited_at,
        }

    owns_client = http_client is None
    timeout = httpx.Timeout(settings.audit_timeout_seconds, connect=6.0)
    client = http_client or httpx.Client(timeout=timeout, verify=True)

    try:
        # 2. Check robots.txt respectfully before fetching target HTML.
        robots_allowed, robots_sitemap_hint = _check_robots_txt(
            initial_target.url,
            client=client,
            user_agent=user_agent,
            resolver=resolver,
            allowed_ports=allowed_ports,
            allow_private_ips=allow_private_ips,
        )
        if not robots_allowed:
            duration_ms = int((time.perf_counter() - start_total) * 1000)
            msg = "Website robots.txt disallows automated auditing of this URL."
            return {
                "audited_url": initial_target.url,
                "final_url": None,
                "audit_engine": "composite",
                "audit_status": "blocked",
                "is_reachable": None,
                "http_status": None,
                "redirect_count": 0,
                "response_time_ms": None,
                "page_size_bytes": None,
                "resource_count": None,
                "has_https": initial_target.scheme == "https",
                "ssl_valid": None,
                "ssl_expires_at": None,
                "mobile_friendly": None,
                "robots_allowed": False,
                "sitemap_found": robots_sitemap_hint,
                "overall_health_score": None,
                "mobile_score": None,
                "performance_score": None,
                "seo_score": None,
                "accessibility_score": None,
                "best_practices_score": None,
                "broken_links_count": 0,
                "detected_tech": [],
                "issues_json": [],
                "security_json": {"robots_allowed": False},
                "seo_json": None,
                "mobile_json": None,
                "performance_json": {"status": "not_completed", "reason": msg},
                "recommendations_json": [],
                "checks_summary_json": [
                    {"check": "robots_txt", "status": "not_completed", "detail": msg}
                ],
                "duration_ms": duration_ms,
                "error_message": msg,
                "audited_at": audited_at,
            }

        checks.append({"check": "robots_txt", "status": "passed", "detail": "Automated check permitted."})

        # 3. Safe HTTPX fetch with manual redirect SSRF validation & size cap.
        try:
            fetch = _safe_stream_get(
                initial_target.url,
                client=client,
                user_agent=user_agent,
                max_bytes=settings.audit_max_response_bytes,
                max_redirects=settings.audit_max_redirects,
                resolver=resolver,
                allowed_ports=allowed_ports,
                allow_private_ips=allow_private_ips,
            )
        except UnsafeUrlError as exc:
            duration_ms = int((time.perf_counter() - start_total) * 1000)
            return {
                "audited_url": initial_target.url,
                "final_url": None,
                "audit_engine": "composite",
                "audit_status": "blocked",
                "is_reachable": False,
                "http_status": None,
                "redirect_count": 0,
                "response_time_ms": None,
                "page_size_bytes": None,
                "resource_count": None,
                "has_https": initial_target.scheme == "https",
                "ssl_valid": None,
                "ssl_expires_at": None,
                "mobile_friendly": None,
                "robots_allowed": True,
                "sitemap_found": None,
                "overall_health_score": None,
                "mobile_score": None,
                "performance_score": None,
                "seo_score": None,
                "accessibility_score": None,
                "best_practices_score": None,
                "broken_links_count": 0,
                "detected_tech": [],
                "issues_json": [
                    {
                        "code": "unsafe_redirect_blocked",
                        "category": "security",
                        "severity": "high",
                        "status": "not_completed",
                        "title": "Unsafe redirect or content blocked",
                        "evidence": str(exc),
                        "recommendation": "Verify the website redirects only to safe public HTML pages.",
                    }
                ],
                "security_json": {"blocked_reason": str(exc)},
                "seo_json": None,
                "mobile_json": None,
                "performance_json": {"status": "not_completed"},
                "recommendations_json": [],
                "checks_summary_json": [
                    {"check": "redirect_safety", "status": "not_completed", "detail": str(exc)}
                ],
                "duration_ms": duration_ms,
                "error_message": str(exc),
                "audited_at": audited_at,
            }
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            duration_ms = int((time.perf_counter() - start_total) * 1000)
            reason = (
                "Website timed out before responding."
                if isinstance(exc, httpx.TimeoutException)
                else f"Website could not be reached ({type(exc).__name__})."
            )
            add_issue(
                "website_unreachable",
                "availability",
                "high",
                "confirmed_issue",
                "Website unreachable during audit",
                reason,
                "Check DNS, hosting uptime, firewall settings, and SSL configuration.",
            )
            checks.append({"check": "availability", "status": "confirmed_issue", "detail": reason})
            return {
                "audited_url": initial_target.url,
                "final_url": None,
                "audit_engine": "httpx",
                "audit_status": "failed",
                "is_reachable": False,
                "http_status": None,
                "redirect_count": 0,
                "response_time_ms": None,
                "page_size_bytes": None,
                "resource_count": None,
                "has_https": initial_target.scheme == "https",
                "ssl_valid": None,
                "ssl_expires_at": None,
                "mobile_friendly": None,
                "robots_allowed": True,
                "sitemap_found": None,
                "overall_health_score": None,
                "mobile_score": None,
                "performance_score": None,
                "seo_score": None,
                "accessibility_score": None,
                "best_practices_score": None,
                "broken_links_count": 0,
                "detected_tech": [],
                "issues_json": issues,
                "security_json": {"error": reason},
                "seo_json": None,
                "mobile_json": None,
                "performance_json": {"status": "not_completed", "reason": reason},
                "recommendations_json": recommendations,
                "checks_summary_json": checks,
                "duration_ms": duration_ms,
                "error_message": reason,
                "audited_at": audited_at,
            }

        has_https = fetch.scheme == "https"
        if fetch.status_code >= 400:
            add_issue(
                "http_error_status",
                "availability",
                "high",
                "confirmed_issue",
                f"Homepage returned HTTP {fetch.status_code}",
                f"GET {fetch.final_url} returned status {fetch.status_code}.",
                "Resolve server/routing errors so visitors and search engines receive HTTP 200.",
            )
            checks.append(
                {
                    "check": "availability",
                    "status": "confirmed_issue",
                    "detail": f"HTTP {fetch.status_code} returned.",
                }
            )
        else:
            checks.append(
                {
                    "check": "availability",
                    "status": "passed",
                    "detail": f"HTTP {fetch.status_code} in {fetch.response_time_ms} ms ({len(fetch.redirect_chain)} redirect(s)).",
                }
            )

        # 4. TLS / HTTPS check (strictly skipped on loopback mocks unless HTTPS).
        ssl_valid: bool | None = None
        ssl_expires_at = None
        tls_details: dict[str, Any] = {}
        if not has_https:
            ssl_valid = False
            add_issue(
                "missing_https",
                "security",
                "high",
                "confirmed_issue",
                "Website is not served over HTTPS",
                f"Final URL remained on plain HTTP: {fetch.final_url}",
                "Install a free TLS certificate (e.g., Let's Encrypt) and enforce HTTPS redirects.",
            )
            checks.append({"check": "https_tls", "status": "confirmed_issue", "detail": "Plain HTTP only."})
        elif allow_private_ips:
            # Skip live TLS verify against synthetic loopback test servers.
            tls_details = {"note": "TLS probe skipped for local test server."}
            checks.append({"check": "https_tls", "status": "not_completed", "detail": "Skipped in local test mode."})
        else:
            tls = check_tls_certificate(
                fetch.hostname,
                fetch.resolved_ip,
                fetch.port,
                timeout_seconds=min(8.0, settings.audit_timeout_seconds),
            )
            ssl_valid = tls.ssl_valid
            ssl_expires_at = tls.expires_at
            tls_details = {
                "tls_version": tls.tls_version,
                "issuer": tls.issuer,
                "expires_at": tls.expires_at.isoformat() if tls.expires_at else None,
                "days_until_expiry": tls.days_until_expiry,
                "error": tls.error,
            }
            if tls.ssl_valid is False:
                add_issue(
                    "invalid_ssl",
                    "security",
                    "high",
                    "confirmed_issue",
                    "SSL/TLS certificate issue detected",
                    tls.error or "Certificate is expired or failed verification.",
                    "Renew or properly configure the SSL/TLS certificate chain immediately.",
                )
                checks.append({"check": "https_tls", "status": "confirmed_issue", "detail": tls.error or "Invalid SSL."})
            elif tls.ssl_valid is True and tls.days_until_expiry is not None and tls.days_until_expiry < 21:
                add_issue(
                    "ssl_expiring_soon",
                    "security",
                    "medium",
                    "potential_issue",
                    "SSL certificate expiring soon",
                    f"Certificate expires in {tls.days_until_expiry} day(s) ({tls.expires_at}).",
                    "Enable automatic TLS certificate renewal.",
                )
                checks.append({"check": "https_tls", "status": "potential_issue", "detail": f"Expires in {tls.days_until_expiry}d."})
            elif tls.ssl_valid is True:
                checks.append({"check": "https_tls", "status": "passed", "detail": f"Valid ({tls.tls_version or 'TLS'})."})
            else:
                checks.append({"check": "https_tls", "status": "not_completed", "detail": tls.error or "TLS check inconclusive."})

        # 5. Security headers observations.
        missing_headers: list[str] = []
        present_headers: dict[str, str] = {}
        for key, label, purpose in _SECURITY_HEADERS:
            if key in fetch.headers:
                present_headers[label] = fetch.headers[key][:180]
            else:
                missing_headers.append(f"{label} — {purpose}")
        if missing_headers:
            add_issue(
                "missing_security_headers",
                "security",
                "low",
                "potential_issue",
                f"{len(missing_headers)} recommended security header(s) not observed",
                "; ".join(h.split(" — ")[0] for h in missing_headers),
                "Configure HSTS, CSP, X-Frame-Options, X-Content-Type-Options, and Referrer-Policy at the web server or CDN.",
            )

        # 6. HTML Analysis via BeautifulSoup4.
        html_text = fetch.body_bytes.decode("utf-8", errors="replace")
        html_result = analyze_html(
            html_text,
            fetch.final_url,
            max_internal_links=settings.audit_max_internal_links,
        )

        # 7. Sitemap check.
        sitemap_found, sitemap_url = _check_sitemap_xml(
            fetch.final_url,
            client=client,
            user_agent=user_agent,
            resolver=resolver,
            allowed_ports=allowed_ports,
            allow_private_ips=allow_private_ips,
        )
        if sitemap_found is None and robots_sitemap_hint is True:
            sitemap_found = True
        seo_data = {**html_result.seo, "sitemap_found": sitemap_found, "sitemap_url": sitemap_url}

        # SEO findings
        if not seo_data["title"]:
            add_issue("missing_title", "seo", "high", "confirmed_issue", "Missing page <title>", "No <title> element found on homepage.", "Add a concise, descriptive 30–60 character page title.")
        elif seo_data["title_length"] < 15 or seo_data["title_length"] > 70:
            add_issue("title_length", "seo", "low", "potential_issue", "Page title length outside ideal range", f"Title length is {seo_data['title_length']} characters.", "Target roughly 30–60 characters for optimal search snippet display.")
        if not seo_data["meta_description"]:
            add_issue("missing_meta_description", "seo", "medium", "confirmed_issue", "Missing meta description", "No <meta name='description'> tag found.", "Add a clear 120–160 character description summarizing services and location.")
        if seo_data["h1_count"] == 0:
            add_issue("missing_h1", "seo", "medium", "confirmed_issue", "Missing primary H1 heading", "No <h1> element found on homepage.", "Add one clear <h1> heading describing the business value proposition.")
        elif seo_data["h1_count"] > 1:
            add_issue("multiple_h1", "seo", "low", "potential_issue", f"Multiple H1 headings found ({seo_data['h1_count']})", "Homepage contains more than one <h1> tag.", "Use a single primary <h1> and organize subsections with <h2>/<h3>.")
        if seo_data["images_missing_alt"] > 0:
            add_issue("missing_image_alt", "seo", "medium", "confirmed_issue", f"{seo_data['images_missing_alt']} image(s) missing alt text", f"{seo_data['images_missing_alt']} of {seo_data['images_total']} <img> tag(s) lack an alt attribute.", "Add meaningful alt descriptions for SEO and screen-reader accessibility.")
        if not seo_data["canonical_url"]:
            add_issue("missing_canonical", "seo", "low", "potential_issue", "Missing canonical link tag", "No <link rel='canonical'> element found.", "Add a canonical URL tag to prevent duplicate indexing issues.")
        if seo_data["noindex"]:
            add_issue("noindex_directive", "seo", "high", "confirmed_issue", "Homepage contains noindex directive", f"Meta robots tag: {seo_data['robots_meta']}", "Remove 'noindex' if this business wants to appear in search engines.")
        if sitemap_found is False:
            add_issue("missing_sitemap", "seo", "low", "potential_issue", "No sitemap.xml found", "GET /sitemap.xml returned 404/410.", "Publish an XML sitemap and reference it in robots.txt.")
        checks.append({"check": "seo_metadata", "status": "passed" if seo_data["title"] and seo_data["meta_description"] else "confirmed_issue", "detail": f"Title: {'Yes' if seo_data['title'] else 'No'}, Description: {'Yes' if seo_data['meta_description'] else 'No'}, Sitemap: {sitemap_found}."})

        # Mixed content check
        if html_result.mixed_content_urls:
            add_issue(
                "mixed_content",
                "security",
                "medium",
                "confirmed_issue",
                f"Mixed HTTP/HTTPS content detected ({len(html_result.mixed_content_urls)})",
                f"Insecure resource example: {html_result.mixed_content_urls[0]}",
                "Update all images, scripts, stylesheets, and iframes to HTTPS URLs.",
            )

        # Accessibility basic check
        if not html_result.accessibility["has_html_lang"]:
            add_issue("missing_html_lang", "accessibility", "low", "confirmed_issue", "Missing HTML lang attribute", "<html> element lacks a lang attribute.", "Set lang='en' (or the site's primary language) on <html>.")
        if html_result.accessibility["inputs_missing_label"] > 0:
            add_issue("unlabeled_inputs", "accessibility", "medium", "confirmed_issue", f"{html_result.accessibility['inputs_missing_label']} form input(s) lack labels", "Detected inputs without <label>, aria-label, or aria-labelledby.", "Associate explicit labels with every form control.")

        # 8. Mobile responsiveness (static + optional Playwright browser check).
        mobile_data = dict(html_result.mobile)
        pw_res = run_optional_playwright_check(
            fetch.final_url,
            enabled=pw_enabled,
            timeout_seconds=settings.audit_timeout_seconds,
        )
        if pw_res["status"] == "completed":
            mobile_data["checked_by_browser"] = True
            mobile_data["horizontal_overflow_detected"] = pw_res["horizontal_overflow_detected"]
            mobile_data["browser_resource_count"] = pw_res["browser_resource_count"]
            checks.append({"check": "playwright_mobile", "status": "confirmed_issue" if pw_res["horizontal_overflow_detected"] else "passed", "detail": f"Overflow: {pw_res['horizontal_overflow_detected']}"})
        else:
            checks.append({"check": "playwright_mobile", "status": "not_completed", "detail": pw_res.get("reason", "Browser check unavailable.")})

        if not mobile_data["viewport_present"]:
            add_issue("missing_viewport", "mobile", "high", "confirmed_issue", "Missing mobile viewport meta tag", "No <meta name='viewport'> element found.", "Add <meta name='viewport' content='width=device-width, initial-scale=1.0'> and test responsive breakpoints.")
        elif not mobile_data["has_device_width"]:
            add_issue("bad_viewport", "mobile", "medium", "confirmed_issue", "Viewport tag does not set width=device-width", f"Found: {mobile_data['viewport_content']}", "Configure viewport width=device-width for proper mobile scaling.")
        if mobile_data["horizontal_overflow_detected"] is True:
            add_issue("mobile_overflow", "mobile", "high", "confirmed_issue", "Horizontal overflow detected on mobile viewport", "Headless Chromium measured scrollWidth > clientWidth at 390px.", "Replace fixed-width containers with responsive CSS flex/grid layouts.")
        elif mobile_data["fixed_width_elements"]:
            add_issue("fixed_width_layout", "mobile", "low", "potential_issue", "Fixed wide inline widths detected", f"Found inline width(s): {mobile_data['fixed_width_elements']}px", "Verify layout does not overflow on mobile screens.")

        # 9. Shallow safe internal broken-link check.
        broken_links: list[dict[str, Any]] = []
        for link_url in html_result.internal_links:
            try:
                link_res = _safe_stream_get(
                    link_url,
                    client=client,
                    user_agent=user_agent,
                    max_bytes=4096,
                    max_redirects=2,
                    resolver=resolver,
                    allowed_ports=allowed_ports,
                    allow_private_ips=allow_private_ips,
                )
                if link_res.status_code >= 400 and link_res.status_code not in {401, 403, 405, 429}:
                    broken_links.append({"url": link_url, "status": link_res.status_code})
            except Exception:
                continue

        if broken_links:
            add_issue(
                "broken_internal_links",
                "technical",
                "medium",
                "confirmed_issue",
                f"{len(broken_links)} broken internal link(s) detected",
                ", ".join(f"{b['url']} ({b['status']})" for b in broken_links[:3]),
                "Fix or redirect broken internal URLs to prevent dead ends and SEO loss.",
            )
            checks.append({"check": "internal_links", "status": "confirmed_issue", "detail": f"{len(broken_links)} broken out of {len(html_result.internal_links)} checked."})
        else:
            checks.append({"check": "internal_links", "status": "passed", "detail": f"Checked {len(html_result.internal_links)} internal link(s); no broken links observed."})

        # 10. Optional Lighthouse performance measurement (never faked as 0!).
        lh_res = run_optional_lighthouse_check(fetch.final_url, enabled=lh_enabled)
        lh_perf = lh_res.get("performance_score")
        checks.append({
            "check": "lighthouse_performance",
            "status": "passed" if lh_perf is not None else "not_completed",
            "detail": f"Lighthouse score: {lh_perf}/100" if lh_perf is not None else lh_res.get("reason", "Unavailable."),
        })

        if lh_perf is not None and lh_perf < 50:
            add_issue(
                "slow_performance",
                "performance",
                "high",
                "confirmed_issue",
                f"Low Lighthouse performance score ({lh_perf}/100)",
                f"Local Lighthouse measured Performance at {lh_perf}/100.",
                "Optimize images (WebP/AVIF), defer unused scripts, minify CSS/JS, and enable caching.",
            )
        elif fetch.response_time_ms > 3000:
            add_issue(
                "slow_response_time",
                "performance",
                "medium",
                "potential_issue",
                f"Slow initial server response ({fetch.response_time_ms} ms)",
                f"HTTPX GET took {fetch.response_time_ms} ms to respond.",
                "Review server TTFB, CDN caching, database queries, and compression.",
            )
        if html_result.performance_hints["potential_large_images_count"] > 0:
            add_issue(
                "unoptimized_images",
                "performance",
                "low",
                "potential_issue",
                "Potential unoptimized images detected",
                f"{html_result.performance_hints['potential_large_images_count']} image(s) lack lazy loading or use heavy PNG/BMP formats.",
                "Convert large photos to WebP/AVIF and add loading='lazy' below the fold.",
            )

        page_size = len(fetch.body_bytes)
        overall, seo_score, mobile_score, a11y_score, perf_score = _compute_subscores_and_health(
            has_https=has_https,
            ssl_valid=ssl_valid,
            mixed_content_count=len(html_result.mixed_content_urls),
            missing_security_headers=len(missing_headers),
            seo=seo_data,
            sitemap_found=sitemap_found,
            mobile=mobile_data,
            broken_links_count=len(broken_links),
            http_status=fetch.status_code,
            response_time_ms=fetch.response_time_ms,
            lighthouse_perf=lh_perf,
            has_html_lang=html_result.accessibility["has_html_lang"],
            inputs_missing_label=html_result.accessibility["inputs_missing_label"],
        )

        # Best practices score matches same rule logic cleanly.
        bp_score = lh_res.get("best_practices_score")
        if bp_score is None:
            bp_score = 100
            if fetch.status_code >= 400:
                bp_score -= 40
            if not has_https or ssl_valid is False:
                bp_score -= 35
            if html_result.mixed_content_urls:
                bp_score -= min(20, len(html_result.mixed_content_urls) * 10)
            if missing_headers:
                bp_score -= min(20, len(missing_headers) * 3)
            if broken_links:
                bp_score -= min(25, len(broken_links) * 8)
            bp_score = max(0, min(100, bp_score))

        # Status honestly marks partial if optional browser/Lighthouse checks were unavailable.
        has_skipped = any(c["status"] == "not_completed" for c in checks)
        audit_status = "partial" if has_skipped and fetch.status_code < 400 else "completed"
        mobile_friendly = mobile_score >= 70
        duration_ms = int((time.perf_counter() - start_total) * 1000)

        return {
            "audited_url": initial_target.url,
            "final_url": fetch.final_url,
            "audit_engine": "composite",
            "audit_status": audit_status,
            "is_reachable": True,
            "http_status": fetch.status_code,
            "redirect_count": len(fetch.redirect_chain),
            "response_time_ms": fetch.response_time_ms,
            "page_size_bytes": page_size,
            "resource_count": html_result.resource_count,
            "has_https": has_https,
            "ssl_valid": ssl_valid,
            "ssl_expires_at": ssl_expires_at,
            "mobile_friendly": mobile_friendly,
            "robots_allowed": True,
            "sitemap_found": sitemap_found,
            "overall_health_score": overall,
            "mobile_score": mobile_score,
            "performance_score": perf_score,
            "seo_score": lh_res.get("seo_score") if lh_res.get("seo_score") is not None else seo_score,
            "accessibility_score": lh_res.get("accessibility_score") if lh_res.get("accessibility_score") is not None else a11y_score,
            "best_practices_score": bp_score,
            "broken_links_count": len(broken_links),
            "detected_tech": html_result.detected_tech,
            "issues_json": issues,
            "security_json": {
                "has_https": has_https,
                "ssl_valid": ssl_valid,
                "tls": tls_details,
                "present_headers": present_headers,
                "missing_headers": missing_headers,
                "mixed_content_count": len(html_result.mixed_content_urls),
                "mixed_content_examples": html_result.mixed_content_urls[:5],
                "redirects": fetch.redirect_chain,
            },
            "seo_json": seo_data,
            "mobile_json": mobile_data,
            "performance_json": {
                **html_result.performance_hints,
                "response_time_ms": fetch.response_time_ms,
                "page_size_bytes": page_size,
                "lighthouse_status": lh_res["status"],
                "lighthouse_performance_score": lh_perf,
                "lighthouse_note": lh_res.get("reason"),
            },
            "recommendations_json": recommendations,
            "checks_summary_json": checks,
            "duration_ms": duration_ms,
            "error_message": None,
            "audited_at": audited_at,
        }
    finally:
        if owns_client:
            client.close()
