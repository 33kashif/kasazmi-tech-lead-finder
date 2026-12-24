"""Pure-Python, BeautifulSoup4 public business contact extractor (Phase 7).

Design & privacy guardrails:
- Extracts ONLY publicly published business-level contact details.
- NEVER guesses email addresses from name patterns.
- Filters out personal free-webmail addresses (unless clearly role-based like info@ or sales@)
  and corporate firstname.lastname@ addresses without a business role keyword.
- Extracts ONLY explicitly published WhatsApp Business numbers (never infers WhatsApp from phone).
- Excludes personal LinkedIn profiles (/in/) and share/intent buttons.
- Note on verification: syntactic validity or matching the company domain does NOT prove
  that a mailbox exists or accepts mail. No verification emails are ever sent.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup

CONTACT_TYPES: tuple[str, ...] = (
    "general_email",
    "sales_email",
    "inquiry_email",
    "business_phone",
    "whatsapp_business",
    "contact_page",
    "social_link",
    "business_address",
)

VERIFICATION_STATUSES: tuple[str, ...] = (
    "publicly_listed",
    "format_valid",
    "domain_verified",
    "website_verified",
    "unverified",
    "outdated",
)

CONFIDENCE_LEVELS: tuple[str, ...] = ("high", "medium", "low")

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}\b")

_LABELED_PHONE_RE = re.compile(
    r"(?i)\b(?:phone|tel|telephone|call(?:\s+us)?|office|landline|hotline|toll[\s\-]?free)\b"
    r"[\s:\-–—\.]{0,5}(\+?\d[\d\s\-\(\)\.]{6,22}\d)"
)

_LABELED_WHATSAPP_RE = re.compile(
    r"(?i)\b(?:whatsapp(?:\s+business)?|wa)\b"
    r"[\s:\-–—\.]{0,5}(\+?\d[\d\s\-\(\)\.]{6,22}\d)"
)

_DATE_LIKE_RE = re.compile(r"^\d{4}[-/\.]\d{1,2}[-/\.]\d{1,2}$|^\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}$")

_ASSET_TLDS = frozenset(
    {"png", "jpg", "jpeg", "gif", "svg", "webp", "ico", "css", "js", "woff", "woff2", "ttf", "pdf"}
)

_BLOCKED_EMAIL_LOCAL_SUBSTRINGS = (
    "noreply",
    "no-reply",
    "donotreply",
    "do-not-reply",
    "mailer-daemon",
    "postmaster",
    "sentry",
    "wixpress",
    "example",
    "test@",
    "privacy-abuse",
)

_BLOCKED_EMAIL_DOMAINS = frozenset(
    {
        "sentry.io",
        "sentry-next.wixpress.com",
        "wixpress.com",
        "w3.org",
        "schema.org",
        "googleapis.com",
        "gravatar.com",
    }
)

_FREE_WEBMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.co.uk",
        "hotmail.com",
        "outlook.com",
        "live.com",
        "msn.com",
        "icloud.com",
        "me.com",
        "mac.com",
        "proton.me",
        "protonmail.com",
        "aol.com",
        "yandex.com",
        "yandex.ru",
        "mail.com",
        "gmx.com",
        "zoho.com",
    }
)

_SALES_ROLES = frozenset(
    {
        "sales",
        "sale",
        "commercial",
        "business",
        "biz",
        "bizdev",
        "rfq",
        "quote",
        "quotes",
        "estimate",
        "estimates",
        "tender",
        "tenders",
        "booking",
        "bookings",
        "order",
        "orders",
        "partner",
        "partners",
        "partnership",
        "partnerships",
        "proposals",
        "proposal",
    }
)

_INQUIRY_ROLES = frozenset(
    {
        "enquiry",
        "enquiries",
        "inquiry",
        "inquiries",
        "contact",
        "contactus",
        "hello",
        "hi",
        "hey",
        "support",
        "help",
        "helpdesk",
        "service",
        "services",
        "customercare",
        "customer",
        "customerservice",
        "care",
        "reception",
        "projects",
        "project",
        "query",
        "queries",
        "ask",
        "connect",
    }
)

_GENERAL_ROLES = frozenset(
    {
        "info",
        "information",
        "office",
        "admin",
        "administration",
        "general",
        "mail",
        "email",
        "team",
        "desk",
        "frontdesk",
        "hq",
        "corporate",
        "company",
        "marketing",
        "media",
        "press",
        "pr",
        "accounts",
        "account",
        "billing",
        "finance",
        "invoice",
        "invoices",
        "hr",
        "careers",
        "career",
        "jobs",
        "recruitment",
        "operations",
        "ops",
        "management",
        "legal",
        "compliance",
        "privacy",
        "feedback",
        "dubai",
        "uae",
        "abudhabi",
        "sharjah",
        "mena",
    }
)

_ALL_BUSINESS_ROLES = _SALES_ROLES | _INQUIRY_ROLES | _GENERAL_ROLES

_SKIP_LINK_EXTENSIONS = (
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".zip",
    ".rar",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".webp",
    ".mp4",
    ".mp3",
)

_SKIP_PAGE_SEGMENTS = (
    "login",
    "signin",
    "signup",
    "register",
    "cart",
    "checkout",
    "wp-admin",
    "wp-login",
    "privacy",
    "terms",
    "cookie",
    "share",
)

_SOCIAL_EXCLUSIONS = {
    "instagram.com": ("/p/", "/reel/", "/reels/", "/explore/", "/stories/", "/share", "/tv/"),
    "facebook.com": ("/sharer", "/share.php", "/dialog/", "/plugins/", "/intent/", "/events/"),
    "twitter.com": ("/intent/", "/share", "/home", "/search", "/hashtag/", "/i/"),
    "x.com": ("/intent/", "/share", "/home", "/search", "/hashtag/", "/i/"),
    "youtube.com": ("/watch", "/embed/", "/results", "/shorts/"),
    "linkedin.com": ("/in/", "/sharearticle", "/sharing/", "/jobs/", "/pulse/", "/feed/"),
}


@dataclass(frozen=True)
class ExtractedContact:
    """Single publicly listed business contact item ready for repository upsert."""

    contact_type: str
    contact_value: str
    normalized_value: str
    source_type: str
    source_url: str
    verification_status: str
    confidence_level: str
    platform_label: str | None = None
    evidence_excerpt: str | None = None


def normalize_domain(raw_domain_or_url: str | None) -> str | None:
    """Return bare lowercase domain without leading 'www.'."""
    if not raw_domain_or_url:
        return None
    val = raw_domain_or_url.strip().lower()
    if "://" in val:
        parsed = urlparse(val)
        host = parsed.hostname or ""
    else:
        host = val.split("/", maxsplit=1)[0].split(":", maxsplit=1)[0]
    if host.startswith("www."):
        host = host[4:]
    return host or None


def domains_match(email_domain: str, website_domain: str | None) -> bool:
    """Return True if email domain matches or is a subdomain of the company's official domain."""
    if not website_domain:
        return False
    ed = normalize_domain(email_domain)
    wd = normalize_domain(website_domain)
    if not ed or not wd:
        return False
    return ed == wd or ed.endswith(f".{wd}")


def normalize_contact_value(contact_type: str, raw_value: str) -> str:
    """Canonical dedup key for each contact type."""
    value = raw_value.strip()
    if contact_type in {"general_email", "sales_email", "inquiry_email"}:
        return value.lower()[:500]
    if contact_type in {"business_phone", "whatsapp_business"}:
        has_plus = value.startswith("+") or value.startswith("00")
        digits = re.sub(r"\D", "", value)
        if value.startswith("00") and len(digits) > 2:
            digits = digits[2:]
        return (f"+{digits}" if has_plus else digits)[:500]
    if contact_type in {"contact_page", "social_link"}:
        parsed = urlparse(value)
        scheme = (parsed.scheme or "https").lower()
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        path = parsed.path.rstrip("/")
        # Preserve only clean non-tracking URL path for stable dedup.
        return urlunparse((scheme, host, path, "", "", ""))[:500]
    # business_address
    collapsed = re.sub(r"\s+", " ", value).strip(" ,.;:-")
    return collapsed.lower()[:500]


def is_valid_email_syntax(email: str) -> bool:
    """Basic RFC-style email format check (syntax only, NOT mailbox verification)."""
    val = email.strip()
    if len(val) < 6 or len(val) > 320 or " " in val:
        return False
    if not _EMAIL_RE.fullmatch(val):
        return False
    local, domain = val.rsplit("@", maxsplit=1)
    if not local or not domain or ".." in val or domain.startswith("-") or domain.endswith("-"):
        return False
    tld = domain.rsplit(".", maxsplit=1)[-1].lower()
    if tld in _ASSET_TLDS:
        return False
    return True


def classify_business_email(email: str) -> str | None:
    """Classify a publicly listed email as business role email, or return None if likely personal.

    Never guesses addresses and errs on the side of privacy:
    - Rejects automated/system addresses (noreply, mailer-daemon, sentry, etc.).
    - Rejects free webmail addresses unless the local part is a clear business role prefix.
    - Rejects corporate personal-name addresses like `john.smith@company.com`.
    """
    cleaned = email.strip().lower()
    if not is_valid_email_syntax(cleaned):
        return None
    local, domain = cleaned.rsplit("@", maxsplit=1)

    if any(token in cleaned for token in _BLOCKED_EMAIL_LOCAL_SUBSTRINGS):
        return None
    if domain in _BLOCKED_EMAIL_DOMAINS or domain.endswith(".wixpress.com"):
        return None

    # Split local part on separators to inspect role keywords vs personal names.
    tokens = [t for t in re.split(r"[._+\-]+", local) if t]
    if not tokens:
        return None

    # Strip trailing digits (e.g., info2@, sales1@) when matching role tokens.
    alpha_tokens = [re.sub(r"\d+$", "", t) for t in tokens if re.sub(r"\d+$", "", t)]
    if not alpha_tokens:
        return None

    has_sales = any(t in _SALES_ROLES for t in alpha_tokens)
    has_inquiry = any(t in _INQUIRY_ROLES for t in alpha_tokens)
    has_general = any(t in _GENERAL_ROLES for t in alpha_tokens)
    has_any_role = has_sales or has_inquiry or has_general

    # Reject free/personal webmail unless clearly a business role inbox.
    if domain in _FREE_WEBMAIL_DOMAINS and not has_any_role:
        return None

    # Reject likely personal corporate addresses (e.g., firstname.lastname@ or j.smith@)
    # when no business role token is present.
    if not has_any_role:
        if len(tokens) >= 2:
            return None
        # Single non-role word on a corporate domain: conservative privacy filter rejects it
        # unless it matches a known business role word.
        return None

    if has_sales:
        return "sales_email"
    if has_inquiry:
        return "inquiry_email"
    return "general_email"


def email_verification_status(
    email: str,
    *,
    website_domain: str | None,
    source_type: str,
) -> tuple[str, str]:
    """Return `(verification_status, confidence_level)`.

    NOTE: `domain_verified` means the email's domain matches the company's official website domain.
    It does NOT confirm that the mailbox exists or accepts email.
    """
    _, domain = email.strip().lower().rsplit("@", maxsplit=1)
    if domains_match(domain, website_domain):
        return "domain_verified", "high"
    if source_type == "osm":
        return "publicly_listed", "medium"
    return "format_valid", "medium"


def _clean_phone_candidate(raw: str) -> str | None:
    stripped = raw.strip().strip(".,;:")
    if _DATE_LIKE_RE.match(stripped):
        return None
    digits = re.sub(r"\D", "", stripped)
    if len(digits) < 7 or len(digits) > 15:
        return None
    if len(set(digits)) == 1:
        return None
    return stripped[:60]


def _classify_social_url(raw_url: str) -> tuple[str, str] | None:
    """Return `(clean_url, platform_label)` for official business social links only."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        return None
    host = parsed.hostname.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path or ""
    low_path = path.lower()
    if not path or path == "/":
        return None

    platform_map = {
        "linkedin.com": "LinkedIn",
        "instagram.com": "Instagram",
        "facebook.com": "Facebook",
        "twitter.com": "X / Twitter",
        "x.com": "X / Twitter",
        "youtube.com": "YouTube",
    }
    matched_host = next((h for h in platform_map if host == h or host.endswith(f".{h}")), None)
    if matched_host is None:
        return None

    if matched_host == "linkedin.com" and not (
        low_path.startswith("/company/") or low_path.startswith("/school/")
    ):
        return None

    for excl in _SOCIAL_EXCLUSIONS.get(matched_host, ()):
        if excl in low_path:
            return None

    if matched_host == "youtube.com" and not any(
        low_path.startswith(p) for p in ("/@", "/channel/", "/c/", "/user/")
    ):
        return None

    clean = urlunparse(("https", host, path.rstrip("/"), "", "", ""))
    return clean[:1000], platform_map[matched_host]


def _extract_whatsapp_from_href(href: str) -> str | None:
    low = href.strip().lower()
    if "wa.me/" in low:
        parsed = urlparse(href.strip())
        candidate = parsed.path.lstrip("/").split("/", maxsplit=1)[0]
        cleaned = _clean_phone_candidate(candidate)
        if cleaned:
            digits = re.sub(r"\D", "", cleaned)
            return f"+{digits}"
    if "api.whatsapp.com/send" in low or low.startswith("whatsapp://"):
        parsed = urlparse(href.strip())
        phone_vals = parse_qs(parsed.query).get("phone", [])
        if phone_vals:
            cleaned = _clean_phone_candidate(phone_vals[0])
            if cleaned:
                digits = re.sub(r"\D", "", cleaned)
                return f"+{digits}"
    return None


def _extract_json_ld_addresses(soup: BeautifulSoup) -> list[str]:
    addresses: list[str] = []

    def _walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                _walk(item)
        elif isinstance(node, dict):
            node_type = str(node.get("@type") or "").lower()
            if node_type == "postaladdress":
                parts = [
                    str(node.get(k) or "").strip()
                    for k in ("streetAddress", "addressLocality", "addressRegion", "postalCode", "addressCountry")
                ]
                joined = ", ".join(p for p in parts if p)
                if 10 <= len(joined) <= 300:
                    addresses.append(joined)
            for value in node.values():
                if isinstance(value, (dict, list)):
                    _walk(value)

    for script in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        _walk(data)
    return addresses


def discover_contact_and_about_pages(
    html: str,
    base_url: str,
    *,
    max_secondary_pages: int = 2,
) -> list[tuple[str, str]]:
    """Return up to `max_secondary_pages` same-origin `(url, source_type)` candidates.

    Prioritizes `contact_page` links over `about_page` links.
    """
    soup = BeautifulSoup(html, "html.parser")
    base_parsed = urlparse(base_url)
    base_host = (base_parsed.hostname or "").lower()
    if base_host.startswith("www."):
        base_host = base_host[4:]
    base_norm = normalize_contact_value("contact_page", base_url)

    contact_candidates: list[str] = []
    about_candidates: list[str] = []
    seen: set[str] = {base_norm}

    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:", "whatsapp:")):
            continue
        joined = urljoin(base_url, href)
        parsed = urlparse(joined)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            continue
        host = parsed.hostname.lower()
        if host.startswith("www."):
            host = host[4:]
        if host != base_host:
            continue

        low_path = parsed.path.lower()
        if any(low_path.endswith(ext) for ext in _SKIP_LINK_EXTENSIONS):
            continue
        if any(seg in low_path for seg in _SKIP_PAGE_SEGMENTS):
            continue

        norm = normalize_contact_value("contact_page", joined)
        if norm in seen:
            continue

        anchor_text = anchor.get_text(" ", strip=True).lower()
        haystack = f"{low_path} {anchor_text}"
        clean_url = urlunparse((parsed.scheme.lower(), parsed.netloc, parsed.path, "", "", ""))[:1000]

        if any(kw in haystack for kw in ("contact-us", "contactus", "contact", "reach-us", "get-in-touch")):
            seen.add(norm)
            contact_candidates.append(clean_url)
        elif any(kw in haystack for kw in ("about-us", "aboutus", "about", "our-company", "location")):
            seen.add(norm)
            about_candidates.append(clean_url)

    ordered: list[tuple[str, str]] = [
        (u, "contact_page") for u in contact_candidates
    ] + [
        (u, "about_page") for u in about_candidates
    ]
    return ordered[: max(0, max_secondary_pages)]


def extract_contacts_from_html(
    html: str,
    *,
    page_url: str,
    source_type: str,
    website_domain: str | None = None,
) -> list[ExtractedContact]:
    """Extract deduplicated public business contacts from a single HTML document."""
    soup = BeautifulSoup(html, "html.parser")
    results: list[ExtractedContact] = []
    seen_keys: set[tuple[str, str]] = set()
    effective_domain = website_domain or normalize_domain(page_url)

    def add_item(
        contact_type: str,
        value: str,
        *,
        verification_status: str,
        confidence_level: str,
        platform_label: str | None = None,
        evidence_excerpt: str | None = None,
        override_source_type: str | None = None,
    ) -> None:
        cleaned = value.strip()
        if not cleaned:
            return
        norm = normalize_contact_value(contact_type, cleaned)
        if not norm:
            return
        key = (contact_type, norm)
        if key in seen_keys:
            return
        seen_keys.add(key)
        results.append(
            ExtractedContact(
                contact_type=contact_type,
                contact_value=cleaned[:1000],
                normalized_value=norm,
                source_type=override_source_type or source_type,
                source_url=page_url[:1000],
                verification_status=verification_status,
                confidence_level=confidence_level,
                platform_label=platform_label,
                evidence_excerpt=evidence_excerpt[:400] if evidence_excerpt else None,
            )
        )

    # 1. JSON-LD structured addresses BEFORE removing <script> tags.
    for addr in _extract_json_ld_addresses(soup):
        add_item(
            "business_address",
            addr,
            verification_status="website_verified",
            confidence_level="high",
            evidence_excerpt=f"JSON-LD PostalAddress on {page_url}",
        )

    # 2. Structured anchors (mailto:, tel:, WhatsApp, official social links).
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        low = href.lower()
        link_text = anchor.get_text(" ", strip=True)

        if low.startswith("mailto:"):
            addr = href[7:].split("?", maxsplit=1)[0].strip()
            ctype = classify_business_email(addr)
            if ctype:
                status, conf = email_verification_status(
                    addr, website_domain=effective_domain, source_type=source_type
                )
                add_item(
                    ctype,
                    addr.lower(),
                    verification_status=status,
                    confidence_level=conf,
                    evidence_excerpt=f"mailto link: {link_text or addr}",
                )
            continue

        if low.startswith("tel:"):
            raw_tel = href[4:].split("?", maxsplit=1)[0]
            phone = _clean_phone_candidate(raw_tel)
            if phone:
                add_item(
                    "business_phone",
                    phone,
                    verification_status="website_verified",
                    confidence_level="high",
                    evidence_excerpt=f"tel link: {link_text or phone}",
                )
            continue

        wa = _extract_whatsapp_from_href(href)
        if wa:
            add_item(
                "whatsapp_business",
                wa,
                verification_status="website_verified",
                confidence_level="high",
                platform_label="WhatsApp Business",
                evidence_excerpt=f"Explicit WhatsApp link: {href[:160]}",
            )
            continue

        social = _classify_social_url(urljoin(page_url, href))
        if social:
            social_url, platform = social
            add_item(
                "social_link",
                social_url,
                verification_status="website_verified",
                confidence_level="medium",
                platform_label=platform,
                evidence_excerpt=f"Official {platform} link on {page_url}",
            )

    # Remove non-visible tags before scanning visible text.
    for tag in soup(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()

    # 3. <address> elements.
    for addr_el in soup.find_all("address"):
        text = re.sub(r"\s+", " ", addr_el.get_text(" ", strip=True)).strip()
        if 10 <= len(text) <= 300:
            add_item(
                "business_address",
                text,
                verification_status="website_verified",
                confidence_level="medium",
                evidence_excerpt=f"<address> tag: {text[:180]}",
            )

    # 4. Visible text scanning for business emails, labeled phones, and labeled WhatsApp.
    visible_text = soup.get_text(separator="\n")
    visible_text = re.sub(r"[ \t]+", " ", visible_text)

    for match in _EMAIL_RE.finditer(visible_text):
        email = match.group(0).strip(".,;:()")
        ctype = classify_business_email(email)
        if ctype:
            status, conf = email_verification_status(
                email, website_domain=effective_domain, source_type=source_type
            )
            add_item(
                ctype,
                email.lower(),
                verification_status=status,
                confidence_level=conf,
                evidence_excerpt=f"Published text on {page_url}",
            )

    for match in _LABELED_PHONE_RE.finditer(visible_text):
        phone = _clean_phone_candidate(match.group(1))
        if phone:
            snippet = match.group(0).strip()
            add_item(
                "business_phone",
                phone,
                verification_status="website_verified",
                confidence_level="medium",
                evidence_excerpt=snippet[:180],
            )

    for match in _LABELED_WHATSAPP_RE.finditer(visible_text):
        wa_phone = _clean_phone_candidate(match.group(1))
        if wa_phone:
            digits = re.sub(r"\D", "", wa_phone)
            formatted = f"+{digits}" if wa_phone.startswith("+") else wa_phone
            snippet = match.group(0).strip()
            add_item(
                "whatsapp_business",
                formatted,
                verification_status="website_verified",
                confidence_level="medium",
                platform_label="WhatsApp Business",
                evidence_excerpt=snippet[:180],
            )

    return results
