"""Local draft export helpers (.txt and RFC-5322 .eml with X-Unsent: 1).

Exports NEVER transmit emails over SMTP or any external service.
"""

from __future__ import annotations

from email.message import EmailMessage
from email.utils import formatdate


def render_draft_as_txt(
    *,
    company_name: str,
    recipient_address: str | None,
    subject: str,
    body: str,
    version_number: int,
    approval_status: str,
) -> str:
    header = [
        f"Company: {company_name}",
        f"To: {recipient_address or '(recipient not set)'}",
        f"Subject: {subject}",
        f"Draft Version: v{version_number}",
        f"Approval Status: {approval_status}",
        "Notice: Local draft only — review & send manually with proper permission.",
        "-" * 72,
        "",
    ]
    return "\n".join(header) + body.strip() + "\n"


def render_draft_as_eml(
    *,
    recipient_address: str | None,
    subject: str,
    body: str,
) -> bytes:
    """Create a standard `.eml` draft marked `X-Unsent: 1` for opening in mail clients."""
    msg = EmailMessage()
    if recipient_address and recipient_address.strip():
        msg["To"] = recipient_address.strip()
    msg["Subject"] = subject.strip()
    msg["Date"] = formatdate(localtime=True)
    msg["X-Unsent"] = "1"
    msg["X-Generated-By"] = "KASAZMI-TECH-Local-Draft"
    msg.set_content(body.strip() + "\n")
    return msg.as_bytes()
