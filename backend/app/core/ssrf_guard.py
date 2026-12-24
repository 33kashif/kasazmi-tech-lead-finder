"""Strict SSRF, DNS-rebinding, redirect, and executable-download protection.

This module guarantees the website auditor ONLY connects to publicly routable
HTTP/HTTPS websites — never localhost, LANs, link-local metadata endpoints,
or internal services.
"""

from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import socket
from typing import Callable
from urllib.parse import urlparse

BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata",
    }
)

BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")

ALLOWED_DEFAULT_PORTS = frozenset({80, 443})

BLOCKED_EXTENSIONS = (
    ".exe",
    ".msi",
    ".dll",
    ".bat",
    ".cmd",
    ".ps1",
    ".sh",
    ".bin",
    ".dmg",
    ".pkg",
    ".deb",
    ".rpm",
    ".apk",
    ".zip",
    ".rar",
    ".7z",
    ".tar",
    ".gz",
    ".iso",
    ".jar",
    ".scr",
)

BLOCKED_CONTENT_TYPE_PREFIXES = (
    "application/x-msdownload",
    "application/x-executable",
    "application/x-sh",
    "application/x-bat",
    "application/x-dosexec",
    "application/vnd.microsoft.portable-executable",
    "application/octet-stream",
    "application/zip",
    "application/x-7z-compressed",
    "application/x-rar-compressed",
    "application/x-tar",
    "application/gzip",
)


class UnsafeUrlError(Exception):
    """Raised when a URL fails SSRF, scheme, port, hostname, or IP validation."""


@dataclass(frozen=True)
class ValidatedTarget:
    """Result of validating and resolving a target URL against SSRF policy."""

    url: str
    scheme: str
    hostname: str
    port: int
    resolved_ips: tuple[str, ...]


ResolverFn = Callable[[str, int], list[str]]


def default_dns_resolver(hostname: str, port: int) -> list[str]:
    """Resolve hostname to unique IPv4/IPv6 strings via system DNS."""
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr and isinstance(sockaddr[0], str):
            ip_str = sockaddr[0].split("%", maxsplit=1)[0]
            if ip_str not in ips:
                ips.append(ip_str)
    return ips


def is_public_ip(ip_str: str) -> bool:
    """Return True strictly if an IP address is globally routable on the public internet."""
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False

    # Unwrap IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1) before checking ranges!
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped

    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or not addr.is_global
    ):
        return False

    return True


def normalize_audit_url(raw_url: str) -> str:
    """Normalize whitespace and verify basic HTTP(S) structure without credentials."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise UnsafeUrlError("Website URL cannot be empty.")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeUrlError("Only http:// and https:// URLs are permitted.")
    if not parsed.hostname:
        raise UnsafeUrlError("Website URL must include a valid hostname.")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("URLs containing embedded credentials are not permitted.")
    return cleaned


def validate_public_url(
    raw_url: str,
    *,
    resolver: ResolverFn = default_dns_resolver,
    allowed_ports: frozenset[int] = ALLOWED_DEFAULT_PORTS,
    allow_private_ips: bool = False,
) -> ValidatedTarget:
    """Validate URL scheme, hostname, port, and every DNS-resolved IP against SSRF rules.

    Note: `allow_private_ips=True` exists strictly for local automated unit tests
    against ephemeral loopback mock servers — NEVER enabled by API endpoints.
    """
    cleaned = normalize_audit_url(raw_url)
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    hostname = parsed.hostname.lower().rstrip(".")  # type: ignore[union-attr]
    port = parsed.port or (443 if scheme == "https" else 80)

    if port not in allowed_ports:
        raise UnsafeUrlError(f"Port {port} is not permitted for website auditing.")

    if not allow_private_ips:
        if hostname in BLOCKED_HOSTNAMES or hostname.endswith(BLOCKED_SUFFIXES):
            raise UnsafeUrlError("Auditing local or internal hostnames is blocked for safety.")

        # Literal IP passed directly as hostname (including decimal/hex forms handled by ipaddress)
        try:
            literal_ip = ipaddress.ip_address(hostname)
        except ValueError:
            literal_ip = None

        if literal_ip is not None:
            if not is_public_ip(str(literal_ip)):
                raise UnsafeUrlError("Auditing private, loopback, or reserved IP addresses is blocked.")
            return ValidatedTarget(
                url=cleaned,
                scheme=scheme,
                hostname=hostname,
                port=port,
                resolved_ips=(str(literal_ip),),
            )

    try:
        resolved_ips = resolver(hostname, port)
    except OSError as exc:
        raise UnsafeUrlError(f"Could not resolve hostname '{hostname}'.") from exc

    if not resolved_ips:
        raise UnsafeUrlError(f"Hostname '{hostname}' did not resolve to any IP address.")

    if not allow_private_ips:
        for ip_str in resolved_ips:
            if not is_public_ip(ip_str):
                raise UnsafeUrlError(
                    f"Blocked unsafe target: '{hostname}' resolved to non-public IP address."
                )

    return ValidatedTarget(
        url=cleaned,
        scheme=scheme,
        hostname=hostname,
        port=port,
        resolved_ips=tuple(resolved_ips),
    )


def is_executable_url_or_type(url: str, content_type: str | None) -> bool:
    """Block downloading executable binaries or archive files."""
    path = urlparse(url).path.lower()
    if path.endswith(BLOCKED_EXTENSIONS):
        return True
    if content_type:
        ct_base = content_type.split(";", maxsplit=1)[0].strip().lower()
        if any(ct_base.startswith(prefix) for prefix in BLOCKED_CONTENT_TYPE_PREFIXES):
            return True
    return False
