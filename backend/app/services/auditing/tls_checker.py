"""Safe TLS/SSL certificate inspection connecting directly to a validated IP (prevents DNS rebinding)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import socket
import ssl


@dataclass(frozen=True)
class TlsCheckResult:
    ssl_valid: bool | None
    tls_version: str | None
    issuer: str | None
    expires_at: date | None
    days_until_expiry: int | None
    error: str | None = None


def check_tls_certificate(
    hostname: str,
    resolved_ip: str,
    port: int = 443,
    *,
    timeout_seconds: float = 8.0,
) -> TlsCheckResult:
    """Inspect peer TLS certificate without exploiting or modifying remote state."""
    context = ssl.create_default_context()
    try:
        family = socket.AF_INET6 if ":" in resolved_ip else socket.AF_INET
        with socket.socket(family, socket.SOCK_STREAM) as raw_sock:
            raw_sock.settimeout(timeout_seconds)
            raw_sock.connect((resolved_ip, port))
            with context.wrap_socket(raw_sock, server_hostname=hostname) as tls_sock:
                cert = tls_sock.getpeercert()
                tls_version = tls_sock.version()
    except ssl.SSLCertVerificationError as exc:
        return TlsCheckResult(
            ssl_valid=False,
            tls_version=None,
            issuer=None,
            expires_at=None,
            days_until_expiry=None,
            error=f"Certificate verification failed: {exc.verify_message}",
        )
    except (OSError, ssl.SSLError) as exc:
        return TlsCheckResult(
            ssl_valid=None,
            tls_version=None,
            issuer=None,
            expires_at=None,
            days_until_expiry=None,
            error=f"Could not complete TLS check: {exc}",
        )

    issuer_parts = cert.get("issuer", ()) if isinstance(cert, dict) else ()
    issuer_name = None
    for rdn in issuer_parts:
        for key, value in rdn:
            if key == "organizationName":
                issuer_name = str(value)
                break
        if issuer_name:
            break

    expires_at: date | None = None
    days_left: int | None = None
    not_after = cert.get("notAfter") if isinstance(cert, dict) else None
    if isinstance(not_after, str):
        try:
            expiry_dt = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(
                tzinfo=timezone.utc
            )
            expires_at = expiry_dt.date()
            days_left = (expiry_dt - datetime.now(timezone.utc)).days
        except ValueError:
            pass

    ssl_valid = True if (days_left is None or days_left >= 0) else False
    return TlsCheckResult(
        ssl_valid=ssl_valid,
        tls_version=tls_version,
        issuer=issuer_name,
        expires_at=expires_at,
        days_until_expiry=days_left,
        error=None,
    )
