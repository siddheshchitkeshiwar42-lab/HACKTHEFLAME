"""PDF text extraction using pypdf (for ACL proceedings, annual reports, and specs)."""

from __future__ import annotations

import io
import os
import re

import httpx

from app.extraction.fetcher import validate_public_url

MAX_PDF_BYTES = 15 * 1024 * 1024
MAX_PDF_PAGES = 15


def is_pdf_url(url: str) -> bool:
    return url.lower().split("?", 1)[0].endswith(".pdf")


def fetch_and_extract_pdf_markdown(url: str) -> tuple[str, list[str]]:
    """Fetch a PDF URL and extract readable Markdown paragraphs (first MAX_PDF_PAGES pages)."""
    safe_url = validate_public_url(url)
    ua = os.getenv("AGENTSEEK_USER_AGENT", "AgentSeek/0.1 (research-bot@agentseek.example)")
    warnings: list[str] = []

    with httpx.Client(
        timeout=20.0,
        follow_redirects=True,
        headers={"User-Agent": ua},
    ) as client:
        resp = client.get(safe_url)
        resp.raise_for_status()
        data = resp.content
        if len(data) > MAX_PDF_BYTES:
            warnings.append(f"PDF truncated check: {len(data)} bytes exceeded {MAX_PDF_BYTES} limit.")
            return "", warnings

    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = min(len(reader.pages), MAX_PDF_PAGES)
    parts: list[str] = []
    for idx in range(pages):
        raw = reader.pages[idx].extract_text() or ""
        cleaned = re.sub(r"[ \t]+", " ", raw).strip()
        if cleaned:
            parts.append(f"## Page {idx + 1}\n\n{cleaned}")

    if not parts:
        warnings.append("PDF contained no extractable text (may be scanned images).")
    elif len(reader.pages) > MAX_PDF_PAGES:
        warnings.append(f"Extracted first {MAX_PDF_PAGES} of {len(reader.pages)} PDF pages.")

    return "\n\n".join(parts), warnings

