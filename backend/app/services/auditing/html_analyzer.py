"""BeautifulSoup HTML analyzer for SEO, mobile, performance proxies, accessibility, and tech clues."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.core.ssrf_guard import is_executable_url_or_type

_FIXED_WIDTH_RE = re.compile(r"width\s*:\s*(\d{3,4})px", re.IGNORECASE)
_JQUERY_VER_RE = re.compile(r"jquery[-.]?(\d+\.\d+(?:\.\d+)?)", re.IGNORECASE)


@dataclass
class HtmlAnalysisResult:
    seo: dict[str, Any]
    mobile: dict[str, Any]
    performance_hints: dict[str, Any]
    accessibility: dict[str, Any]
    mixed_content_urls: list[str] = field(default_factory=list)
    detected_tech: list[str] = field(default_factory=list)
    internal_links: list[str] = field(default_factory=list)
    resource_count: int = 0
    images_total: int = 0


def analyze_html(
    html_text: str,
    final_url: str,
    *,
    max_internal_links: int = 8,
) -> HtmlAnalysisResult:
    """Parse HTML safely and extract evidence-backed technical findings."""
    soup = BeautifulSoup(html_text, "html.parser")
    parsed_base = urlparse(final_url)
    base_origin = f"{parsed_base.scheme.lower()}://{parsed_base.netloc.lower()}"
    is_https_page = parsed_base.scheme.lower() == "https"

    # --- SEO ---
    title_tag = soup.find("title")
    title_text = title_tag.get_text(strip=True) if title_tag else None
    meta_desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    meta_desc = (
        str(meta_desc_tag.get("content", "")).strip() if meta_desc_tag else None
    ) or None
    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in [x.lower() for x in (v if isinstance(v, list) else [v])]})
    canonical_url = str(canonical_tag.get("href", "")).strip() if canonical_tag else None
    robots_tag = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
    robots_meta = str(robots_tag.get("content", "")).strip() if robots_tag else None

    h1_tags = [h.get_text(strip=True) for h in soup.find_all("h1")]
    headings = [int(tag.name[1]) for tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]
    heading_skips = 0
    for idx in range(1, len(headings)):
        if headings[idx] - headings[idx - 1] > 1:
            heading_skips += 1

    imgs = soup.find_all("img")
    images_missing_alt = 0
    images_missing_lazy = 0
    images_missing_dimensions = 0
    potential_large_image_hints: list[str] = []
    for img in imgs:
        alt = img.get("alt")
        if alt is None:
            images_missing_alt += 1
        src = str(img.get("src", "")).strip()
        if not img.get("loading"):
            images_missing_lazy += 1
        if not (img.get("width") and img.get("height")):
            images_missing_dimensions += 1
        if src.lower().endswith((".bmp", ".tiff")) or (
            src.lower().endswith(".png") and not img.get("loading")
        ):
            potential_large_image_hints.append(urljoin(final_url, src)[:200])

    # --- Mobile ---
    viewport_tag = soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
    viewport_content = (
        str(viewport_tag.get("content", "")).strip() if viewport_tag else None
    ) or None
    has_device_width = bool(
        viewport_content and "width=device-width" in viewport_content.lower().replace(" ", "")
    )
    large_fixed_widths: list[int] = []
    for elem in soup.find_all(style=True):
        match = _FIXED_WIDTH_RE.search(str(elem.get("style", "")))
        if match and int(match.group(1)) > 500:
            large_fixed_widths.append(int(match.group(1)))

    # --- Resources & Mixed Content ---
    scripts = soup.find_all("script", src=True)
    stylesheets = soup.find_all("link", attrs={"rel": lambda v: v and "stylesheet" in [x.lower() for x in (v if isinstance(v, list) else [v])]})
    iframes = soup.find_all("iframe", src=True)
    resource_count = len(imgs) + len(scripts) + len(stylesheets) + len(iframes)

    mixed_content_urls: list[str] = []
    if is_https_page:
        for tag, attr in ((imgs, "src"), (scripts, "src"), (stylesheets, "href"), (iframes, "src")):
            for node in tag:
                val = str(node.get(attr, "")).strip()
                if val.lower().startswith("http://"):
                    mixed_content_urls.append(val[:250])

    # --- Basic Accessibility ---
    html_tag = soup.find("html")
    has_html_lang = bool(html_tag and str(html_tag.get("lang", "")).strip())
    inputs = [
        inp
        for inp in soup.find_all("input")
        if str(inp.get("type", "text")).lower() not in {"hidden", "submit", "button", "reset"}
    ]
    labeled_ids = {str(lbl.get("for", "")).strip() for lbl in soup.find_all("label") if lbl.get("for")}
    inputs_missing_label = 0
    for inp in inputs:
        inp_id = str(inp.get("id", "")).strip()
        if (
            not inp.get("aria-label")
            and not inp.get("aria-labelledby")
            and (not inp_id or inp_id not in labeled_ids)
            and inp.find_parent("label") is None
        ):
            inputs_missing_label += 1

    # --- Technology Detection Clues ---
    detected_tech: list[str] = []
    gen_tag = soup.find("meta", attrs={"name": re.compile(r"^generator$", re.I)})
    if gen_tag and gen_tag.get("content"):
        detected_tech.append(str(gen_tag["content"]).strip()[:80])
    lower_html = html_text.lower()
    for clue, label in (
        ("wp-content/", "WordPress"),
        ("cdn.shopify.com", "Shopify"),
        ("wixstatic.com", "Wix"),
        ("squarespace.com", "Squarespace"),
        ("__next", "Next.js"),
        ("react", "React"),
        ("bootstrap", "Bootstrap"),
    ):
        if clue in lower_html and label not in detected_tech:
            detected_tech.append(label)
    for jq_match in _JQUERY_VER_RE.findall(lower_html):
        label = f"jQuery {jq_match}"
        if label not in detected_tech:
            detected_tech.append(label)
            break
    if soup.find(["font", "marquee", "center"]):
        detected_tech.append("Deprecated HTML tags")

    # --- Internal Links (for safe shallow broken-link check) ---
    internal_links: list[str] = []
    seen_links: set[str] = {final_url.rstrip("/")}
    for anchor in soup.find_all("a", href=True):
        href = str(anchor.get("href", "")).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
            continue
        absolute = urljoin(final_url, href).split("#", maxsplit=1)[0]
        parsed_link = urlparse(absolute)
        if parsed_link.scheme.lower() not in {"http", "https"}:
            continue
        if f"{parsed_link.scheme.lower()}://{parsed_link.netloc.lower()}" != base_origin:
            continue
        if is_executable_url_or_type(absolute, None):
            continue
        norm_link = absolute.rstrip("/")
        if norm_link in seen_links:
            continue
        seen_links.add(norm_link)
        internal_links.append(absolute)
        if len(internal_links) >= max_internal_links:
            break

    return HtmlAnalysisResult(
        seo={
            "title": title_text,
            "title_length": len(title_text) if title_text else 0,
            "meta_description": meta_desc,
            "meta_description_length": len(meta_desc) if meta_desc else 0,
            "h1_count": len(h1_tags),
            "h1_sample": h1_tags[:2],
            "heading_skips": heading_skips,
            "images_total": len(imgs),
            "images_missing_alt": images_missing_alt,
            "canonical_url": canonical_url,
            "robots_meta": robots_meta,
            "noindex": bool(robots_meta and "noindex" in robots_meta.lower()),
        },
        mobile={
            "viewport_present": viewport_content is not None,
            "viewport_content": viewport_content,
            "has_device_width": has_device_width,
            "fixed_width_elements": large_fixed_widths[:5],
            "horizontal_overflow_detected": None,
            "checked_by_browser": False,
        },
        performance_hints={
            "html_bytes": len(html_text.encode("utf-8")),
            "resource_count": resource_count,
            "scripts_count": len(scripts),
            "stylesheets_count": len(stylesheets),
            "images_count": len(imgs),
            "images_missing_lazy": images_missing_lazy,
            "images_missing_dimensions": images_missing_dimensions,
            "potential_large_images_count": len(potential_large_image_hints),
            "potential_large_images": potential_large_image_hints[:5],
        },
        accessibility={
            "has_html_lang": has_html_lang,
            "inputs_total": len(inputs),
            "inputs_missing_label": inputs_missing_label,
            "images_missing_alt": images_missing_alt,
        },
        mixed_content_urls=mixed_content_urls[:10],
        detected_tech=detected_tech[:12],
        internal_links=internal_links,
        resource_count=resource_count,
        images_total=len(imgs),
    )
