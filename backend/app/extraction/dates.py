"""Date extraction (JSON-LD, meta tags, <time>) and deprecation/outdated detection."""

from __future__ import annotations

import json
import re
from typing import Any

from bs4 import BeautifulSoup

_DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
_OUTDATED_RE = re.compile(
    r"\b(deprecated|archived|superseded|obsolete|end[- ]of[- ]life|no longer maintained|"
    r"no longer in effect|amended by|replaced by|historical only)\b",
    re.IGNORECASE,
)

_META_DATE_KEYS = (
    ("property", "article:published_time"),
    ("property", "article:modified_time"),
    ("property", "og:updated_time"),
    ("name", "date"),
    ("name", "pubdate"),
    ("name", "publish_date"),
    ("name", "DC.date.issued"),
    ("name", "dc.date.issued"),
    ("itemprop", "datePublished"),
    ("itemprop", "dateModified"),
)


def normalize_iso_date(raw: Any) -> str | None:
    """Extract YYYY-MM-DD from a date string, or return None. Never invents dates."""
    if not raw or not isinstance(raw, str):
        return None
    m = _DATE_PREFIX_RE.match(raw.strip())
    return m.group(1) if m else None


def _date_from_jsonld_obj(obj: Any) -> str | None:
    if isinstance(obj, list):
        for item in obj:
            found = _date_from_jsonld_obj(item)
            if found:
                return found
    elif isinstance(obj, dict):
        for key in ("datePublished", "dateModified", "dateCreated"):
            found = normalize_iso_date(obj.get(key))
            if found:
                return found
        if "@graph" in obj:
            return _date_from_jsonld_obj(obj["@graph"])
    return None


def extract_source_date(html: str) -> str | None:
    """Extract source publication/update date from JSON-LD, meta tags, or <time>."""
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw_json = script.string or script.get_text()
        if not raw_json:
            continue
        try:
            parsed = json.loads(raw_json)
        except Exception:
            continue
        found = _date_from_jsonld_obj(parsed)
        if found:
            return found

    for attr, val in _META_DATE_KEYS:
        tag = soup.find("meta", attrs={attr: val})
        if tag and tag.get("content"):
            found = normalize_iso_date(tag["content"])
            if found:
                return found

    for time_tag in soup.find_all("time"):
        dt = time_tag.get("datetime") or time_tag.get_text(" ", strip=True)
        found = normalize_iso_date(dt)
        if found:
            return found

    return None


def detect_outdated_markers(title: str, text: str) -> list[str]:
    """Return reasons if title/text clearly marks the page as deprecated/archived/superseded."""
    combined = f"{title} {text}".strip()
    matches = sorted({m.group(1).lower() for m in _OUTDATED_RE.finditer(combined)})
    if not matches:
        return []
    return [f"page marked {', '.join(matches)}"]
