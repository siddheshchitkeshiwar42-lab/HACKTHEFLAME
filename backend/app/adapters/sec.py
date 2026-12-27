"""Find the balance-sheet page inside a SEC filing folder."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

_SEC_FOLDER_RE = re.compile(r"(/Archives/edgar/data/\d+/\d{18})(?:/|$)", re.IGNORECASE)


def filing_folder_url(url: str) -> str | None:
    """Return the base SEC filing folder URL containing FilingSummary.xml."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host.endswith("sec.gov"):
        return None
    m = _SEC_FOLDER_RE.search(parsed.path)
    if not m:
        return None
    scheme = parsed.scheme or "https"
    return f"{scheme}://{parsed.netloc}{m.group(1)}"


def balance_sheet_url(filing_summary_xml: str, folder_url: str) -> str | None:
    """Parse FilingSummary.xml and return the primary balance-sheet report URL.

    Skips parenthetical, detail, table, and policy sub-reports.
    """
    try:
        root = ET.fromstring(filing_summary_xml)
    except ET.ParseError:
        return None
    for rep in root.iter("Report"):
        name = (rep.findtext("ShortName") or "").lower()
        page = rep.findtext("HtmlFileName") or rep.findtext("XmlFileName")
        if (
            page
            and re.search(r"balance sheets?|financial position", name)
            and not re.search(r"parenthetical|detail|table|polic", name)
        ):
            return folder_url.rstrip("/") + "/" + page.lstrip("/")
    return None
