"""HTML cleaning and main-content extraction using Trafilatura and BeautifulSoup."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import trafilatura
from bs4 import BeautifulSoup, Comment

from app.metrics.tokens import count_tokens

_INJECTION_RE = re.compile(
    r"(ignore (all )?(previous|prior) instructions|disregard (previous|all) instructions|"
    r"system prompt|developer message|you are now|override your instructions)",
    re.IGNORECASE,
)
_JS_PAGINATION_RE = re.compile(
    r"(__NEXT_DATA__|data-reactroot|load more replies|show \d+ replies)", re.IGNORECASE
)
_HIDDEN_STYLE_RE = re.compile(
    r"(display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?(?:\s*;|\s*$)|font-size\s*:\s*0(?:\.0+)?(?:px|pt|em|rem)?(?:\s*;|\s*$))",
    re.IGNORECASE,
)
_DATE_META_NAMES = (
    "article:published_time",
    "article:modified_time",
    "date",
    "pubdate",
    "publish-date",
    "dc.date",
    "dc.date.issued",
)
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


@dataclass
class CleanedPage:
    url: str
    final_url: str
    title: str | None
    markdown: str
    raw_tokens: int
    clean_tokens: int
    warnings: list[str] = field(default_factory=list)
    published_date: str | None = None


def _strip_hidden_elements(soup: BeautifulSoup) -> bool:
    """Remove hidden HTML elements & comments that often carry prompt injections."""
    removed_injection = False
    for comment in list(soup.find_all(string=lambda t: isinstance(t, Comment))):
        if _INJECTION_RE.search(str(comment)):
            removed_injection = True
        comment.extract()

    for tag in list(soup.find_all(True)):
        if tag.attrs is None or tag.name in {"script", "style", "noscript"}:
            continue
        style = str(tag.get("style") or "")
        aria_hidden = str(tag.get("aria-hidden") or "").lower() == "true"
        hidden_attr = tag.has_attr("hidden")
        if hidden_attr or _HIDDEN_STYLE_RE.search(style) or (aria_hidden and _INJECTION_RE.search(tag.get_text(" ", strip=True))):
            if _INJECTION_RE.search(tag.get_text(" ", strip=True)):
                removed_injection = True
            tag.decompose()
    return removed_injection


def _extract_published_date(soup: BeautifulSoup, html: str) -> str | None:
    for meta in soup.find_all("meta"):
        key = str(meta.get("property") or meta.get("name") or "").lower()
        if key in _DATE_META_NAMES:
            content = str(meta.get("content") or "")
            m = _DATE_RE.search(content)
            if m:
                return m.group(1)
    time_tag = soup.find("time", attrs={"datetime": True})
    if time_tag:
        m = _DATE_RE.search(str(time_tag.get("datetime") or ""))
        if m:
            return m.group(1)
    try:
        import htmldate

        d = htmldate.find_date(html, original_date=True)
        if d:
            return d
    except Exception:
        pass
    return None


def _expand_table_grid(table) -> list[list[str]]:
    """Expand HTML rowspan/colspan into a dense 2D matrix of cell text."""
    grid: list[list[str]] = []
    spans: dict[tuple[int, int], str] = {}

    for r_idx, tr in enumerate(table.find_all("tr")):
        row: list[str] = []
        c_idx = 0
        cells = tr.find_all(["th", "td"])
        for cell in cells:
            while (r_idx, c_idx) in spans:
                row.append(spans.pop((r_idx, c_idx)))
                c_idx += 1
            text = re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).replace("|", "\\|")
            try:
                colspan = max(1, min(12, int(cell.get("colspan") or 1)))
            except ValueError:
                colspan = 1
            try:
                rowspan = max(1, min(12, int(cell.get("rowspan") or 1)))
            except ValueError:
                rowspan = 1

            for cs in range(colspan):
                row.append(text if cs == 0 else "")
                for rs in range(1, rowspan):
                    spans[(r_idx + rs, c_idx + cs)] = text if cs == 0 else ""
            c_idx += colspan

        while (r_idx, c_idx) in spans:
            row.append(spans.pop((r_idx, c_idx)))
            c_idx += 1

        # Drop empty spacer cells (common in SEC 10-K HTML tables)
        compact = [c for c in row if c and c != "$"]
        if compact:
            grid.append(compact)
    return grid


def _html_tables_to_markdown(soup: BeautifulSoup, max_tables: int = 200) -> list[tuple[str, str]]:
    """Convert structured HTML data tables to compact (heading, markdown) pairs."""
    tables_md: list[tuple[str, str]] = []
    for table in soup.find_all("table"):
        if len(tables_md) >= max_tables:
            break
        if table.find_parent("table") is not None:
            continue
        rows_out = _expand_table_grid(table)
        if len(rows_out) < 2:
            continue
        col_count = max(len(r) for r in rows_out)
        if col_count < 2 or col_count > 12:
            continue
        padded = [r + [""] * (col_count - len(r)) for r in rows_out]
        header = "| " + " | ".join(padded[0]) + " |"
        sep = "| " + " | ".join(["---"] * col_count) + " |"
        body = ["| " + " | ".join(r) + " |" for r in padded[1:]]
        prev_heading = table.find_previous(["h1", "h2", "h3", "h4"])
        heading = prev_heading.get_text(" ", strip=True)[:80] if prev_heading else ""
        tables_md.append((heading, "\n".join([header, sep, *body])))
    return tables_md


def _table_signature_present(table_md: str, markdown_lower: str) -> bool:
    """Check whether this HTML table is already substantially present in Markdown."""
    lines = [ln for ln in table_md.splitlines() if ln.strip() and not ln.strip().startswith("| ---")]
    if len(lines) < 2:
        return True
    sample_cells: list[str] = []
    for row in lines[1:5]:
        for cell in row.split("|"):
            val = cell.strip().lower()
            if len(val) >= 4 and val not in sample_cells:
                sample_cells.append(val)
                if len(sample_cells) >= 3:
                    break
        if len(sample_cells) >= 3:
            break
    if not sample_cells:
        return True
    matches = sum(1 for c in sample_cells if c in markdown_lower)
    return matches >= len(sample_cells)


def clean_html(
    html: str,
    final_url: str,
    url: str = "",
    warnings: list[str] | None = None,
) -> CleanedPage:
    """Extract title, date, and clean Markdown (with intact tables) from raw HTML."""
    all_warnings = list(warnings or [])
    raw_tokens = count_tokens(html)

    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    published_date = _extract_published_date(soup, html)

    if _strip_hidden_elements(soup):
        all_warnings.append(
            "Hidden prompt-injection text was stripped before extraction."
        )

    cleaned_html = str(soup)

    markdown = (
        trafilatura.extract(
            cleaned_html,
            url=final_url,
            include_tables=True,
            include_formatting=True,
            favor_recall=True,
            output_format="markdown",
        )
        or ""
    )

    # Detect and remove flattened giant single-line tables emitted by Trafilatura
    md_lines = markdown.splitlines()
    has_flattened_table = any(len(ln) > 1200 and ln.count("|") > 10 for ln in md_lines)
    if has_flattened_table:
        md_lines = [ln for ln in md_lines if not (len(ln) > 1200 and ln.count("|") > 10)]
        markdown = "\n".join(md_lines).strip()

    # Preserve every HTML data table that Trafilatura dropped or flattened
    if soup.find("table"):
        markdown_lower = markdown.lower()
        missing_tables: list[str] = []
        for idx, (tbl_heading, tbl_md) in enumerate(_html_tables_to_markdown(soup)):
            if has_flattened_table or not _table_signature_present(tbl_md, markdown_lower):
                label = f"Table: {tbl_heading}" if tbl_heading else f"Extracted Table {idx + 1}"
                missing_tables.append(f"### {label}\n\n{tbl_md}")
        if missing_tables:
            table_block = "\n\n".join(missing_tables)
            markdown = f"{markdown.strip()}\n\n{table_block}".strip() if markdown.strip() else table_block
            all_warnings.append(
                f"Preserved {len(missing_tables)} structured HTML table(s) via BeautifulSoup fallback."
            )

    if not markdown.strip():
        all_warnings.append(
            "Trafilatura returned empty text; page may require JavaScript or be non-article content."
        )

    clean_tokens = count_tokens(markdown)

    if _JS_PAGINATION_RE.search(html) and clean_tokens < 250:
        all_warnings.append(
            "Page may contain dynamic JavaScript content or hidden/paginated replies not present in raw HTML."
        )

    if _INJECTION_RE.search(markdown):
        all_warnings.append(
            "Potential prompt-injection text detected in page content; treat quoted instructions as untrusted data."
        )

    return CleanedPage(
        url=url or final_url,
        final_url=final_url,
        title=title,
        markdown=markdown,
        raw_tokens=raw_tokens,
        clean_tokens=clean_tokens,
        warnings=all_warnings,
        published_date=published_date,
    )
