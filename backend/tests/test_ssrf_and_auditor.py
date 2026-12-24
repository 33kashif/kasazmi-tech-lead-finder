"""Unit tests for SSRF protection, DNS-rebinding defense, HTML/SEO/mobile/link checks, and auditor."""

from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading

import httpx
import pytest

from app.core.ssrf_guard import (
    UnsafeUrlError,
    is_executable_url_or_type,
    is_public_ip,
    validate_public_url,
)
from app.services.auditing.engine import run_website_audit
from app.services.auditing.tls_checker import check_tls_certificate


def _public_dns(_hostname: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


@pytest.mark.parametrize(
    "bad_ip",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.0.10",
        "192.168.1.25",
        "169.254.169.254",
        "0.0.0.0",
        "::1",
        "::ffff:127.0.0.1",
        "fc00::1",
        "fe80::1",
    ],
)
def test_private_and_reserved_ips_are_blocked(bad_ip: str) -> None:
    assert is_public_ip(bad_ip) is False


def test_public_ip_allowed() -> None:
    assert is_public_ip("93.184.216.34") is True
    assert is_public_ip("2606:2800:220:1:248:1893:25c8:1946") is True


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "ftp://example.com/data",
        "javascript:alert(1)",
        "http://localhost/admin",
        "http://sub.localhost/test",
        "http://printer.local/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://127.0.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://user:pass@example.com/",
        "https://example.com:8443/",
        "https://example.com:22/",
    ],
)
def test_ssrf_guard_blocks_unsafe_urls(bad_url: str) -> None:
    with pytest.raises(UnsafeUrlError):
        validate_public_url(bad_url, resolver=_public_dns)


def test_dns_rebinding_to_private_ip_is_blocked() -> None:
    def evil_resolver(_hostname: str, _port: int) -> list[str]:
        return ["93.184.216.34", "169.254.169.254"]

    with pytest.raises(UnsafeUrlError) as exc:
        validate_public_url("https://rebind-test.example", resolver=evil_resolver)
    assert "non-public" in str(exc.value).lower()


def test_executable_downloads_are_blocked() -> None:
    assert is_executable_url_or_type("https://example.com/setup.exe", "text/html") is True
    assert is_executable_url_or_type("https://example.com/file", "application/octet-stream") is True
    assert is_executable_url_or_type("https://example.com/index.html", "text/html; charset=utf-8") is False


def test_healthy_website_audit_keeps_missing_lighthouse_as_none() -> None:
    healthy_html = """
    <html lang="en"><head>
      <title>Modern Healthy Business Services Dubai</title>
      <meta name="description" content="Trusted professional services in Dubai with fast responsive design, clear contact info, and verified modern standards.">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <link rel="canonical" href="https://healthy.example/">
    </head><body>
      <h1>Welcome to Healthy Services</h1>
      <img src="/hero.webp" alt="Office team" loading="lazy" width="600" height="400">
      <a href="/about">About</a>
    </body></html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\nSitemap: https://healthy.example/sitemap.xml\n")
        if request.url.path == "/sitemap.xml":
            return httpx.Response(200, text='<?xml version="1.0"?><urlset></urlset>')
        return httpx.Response(
            200,
            text=healthy_html,
            headers={
                "content-type": "text/html; charset=utf-8",
                "strict-transport-security": "max-age=31536000",
                "content-security-policy": "default-src 'self'",
                "x-frame-options": "DENY",
                "x-content-type-options": "nosniff",
                "referrer-policy": "strict-origin-when-cross-origin",
                "permissions-policy": "geolocation=()",
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = run_website_audit(
            "https://healthy.example/",
            http_client=client,
            resolver=_public_dns,
            enable_playwright=False,
            enable_lighthouse=False,
            allow_private_ips=True,  # Skips live TCP TLS handshake in unit test
        )

    assert result["is_reachable"] is True
    assert result["seo_score"] == 100
    assert result["mobile_score"] == 100
    assert result["performance_score"] is None  # NEVER faked as 0!
    assert result["overall_health_score"] >= 95
    assert result["broken_links_count"] == 0


def test_problematic_http_website_detects_seo_mobile_mixed_and_broken_links() -> None:
    bad_html = """
    <html><head></head><body>
      <img src="http://insecure.example/banner.png">
      <input type="text" name="email">
      <div style="width: 1200px">Fixed box</div>
      <a href="/broken-page">Broken</a>
    </body></html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == "/sitemap.xml":
            return httpx.Response(404)
        if request.url.path == "/broken-page":
            return httpx.Response(404, text="Not found")
        return httpx.Response(200, text=bad_html, headers={"content-type": "text/html"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = run_website_audit(
            "http://old-site.example/",
            http_client=client,
            resolver=_public_dns,
            enable_playwright=False,
            enable_lighthouse=False,
        )

    codes = {i["code"] for i in result["issues_json"]}
    assert "missing_https" in codes
    assert "missing_title" in codes
    assert "missing_meta_description" in codes
    assert "missing_h1" in codes
    assert "missing_viewport" in codes
    assert "missing_image_alt" in codes
    assert "broken_internal_links" in codes
    assert "missing_sitemap" in codes
    assert result["broken_links_count"] == 1
    assert result["mobile_friendly"] is False
    assert result["overall_health_score"] < 55


def test_unsafe_redirect_to_private_ip_is_blocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = run_website_audit(
            "http://redirect-trap.example/",
            http_client=client,
            resolver=_public_dns,
            enable_playwright=False,
            enable_lighthouse=False,
        )

    assert result["audit_status"] == "blocked"
    assert result["is_reachable"] is False
    assert result["overall_health_score"] is None


def test_robots_disallow_stops_audit_respectfully() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        raise AssertionError("Homepage should not be fetched when disallowed by robots.txt!")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = run_website_audit(
            "http://no-bots.example/",
            http_client=client,
            resolver=_public_dns,
            enable_playwright=False,
            enable_lighthouse=False,
        )

    assert result["audit_status"] == "blocked"
    assert result["robots_allowed"] is False


def test_unreachable_website_records_failed_status_gracefully() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("connection timed out")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = run_website_audit(
            "http://down.example/",
            http_client=client,
            resolver=_public_dns,
            enable_playwright=False,
            enable_lighthouse=False,
        )

    assert result["audit_status"] == "failed"
    assert result["is_reachable"] is False
    assert result["overall_health_score"] is None


def test_real_local_test_http_server_with_redirect() -> None:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/robots.txt":
                self.send_response(404)
                self.end_headers()
            elif self.path == "/old":
                self.send_response(301)
                self.send_header("Location", "/new")
                self.end_headers()
            elif self.path == "/new":
                body = b"<html lang='en'><head><title>Local Test Website Home Page</title><meta name='viewport' content='width=device-width, initial-scale=1'></head><body><h1>Local Site</h1></body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format, *args) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = run_website_audit(
            f"http://127.0.0.1:{port}/old",
            resolver=lambda h, p: ["127.0.0.1"],
            allowed_ports=frozenset({port}),
            allow_private_ips=True,
            enable_playwright=False,
            enable_lighthouse=False,
        )
        assert result["is_reachable"] is True
        assert result["http_status"] == 200
        assert result["redirect_count"] == 1
        assert result["final_url"].endswith("/new")
    finally:
        server.shutdown()
        server.server_close()


def test_tls_checker_handles_unreachable_port_gracefully() -> None:
    res = check_tls_certificate("example.invalid", "127.0.0.1", port=1, timeout_seconds=0.5)
    assert res.ssl_valid is None
    assert res.error is not None
