"""HTML cleaning and main-content extraction using Trafilatura and BeautifulSoup."""

from __future__ import annotations

from dataclasses import dataclass, field

import trafilatura
from bs4 import BeautifulSoup

from app.metrics.tokens import count_tokens


@dataclass
class CleanedPage:
    url: str
    final_url: str
    title: str | None
    markdown: str
    raw_tokens: int
    clean_tokens: int
    warnings: list[str] = field(default_factory=list)


def clean_html(
    html: str,
    final_url: str,
    url: str = "",
    warnings: list[str] | None = None,
) -> CleanedPage:
    """Extract title and clean Markdown main text from raw HTML."""
    all_warnings = list(warnings or [])
    raw_tokens = count_tokens(html)

    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else None

    markdown = (
        trafilatura.extract(
            html,
            url=final_url,
            include_tables=True,
            include_formatting=True,
            output_format="markdown",
        )
        or ""
    )

    if not markdown.strip():
        all_warnings.append(
            "Trafilatura returned empty text; page may require JavaScript or be non-article content."
        )

    clean_tokens = count_tokens(markdown)

    return CleanedPage(
        url=url or final_url,
        final_url=final_url,
        title=title,
        markdown=markdown,
        raw_tokens=raw_tokens,
        clean_tokens=clean_tokens,
        warnings=all_warnings,
    )
