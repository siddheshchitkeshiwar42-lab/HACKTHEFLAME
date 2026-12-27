"""HTML cleaning, locked-page detection, and main-content extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

import trafilatura
from bs4 import BeautifulSoup, Comment

from app.extraction.dates import detect_outdated_markers, extract_source_date
from app.extraction.sanitizer import sanitize_prompt_injection, strip_hidden_html
from app.metrics.tokens import count_tokens

_LOGIN_URL_RE = re.compile(r"/(login|signin|sign-in|auth|sso|accounts/login)(/|$|\?)", re.IGNORECASE)
_LOGIN_TEXT_RE = re.compile(
    r"(sign in to continue|log in to continue|please log in|please sign in|"
    r"enter your password|authentication required|sign in with your)",
    re.IGNORECASE,
)
_JS_PAGINATION_RE = re.compile(
    r"(__NEXT_DATA__|data-reactroot|load more replies|show \d+ replies)", re.IGNORECASE
)
_PAYWALL_TEXT_RE = re.compile(
    r"(subscribe to read|subscription required|this content is for subscribers|"
    r"unlock this article|become a member to read|already a subscriber|to continue reading, subscribe)",
    re.IGNORECASE,
)
_MIN_READABLE_CHARS = 30
_MIN_READABLE_WORDS = 5


def detect_locked_page(
    status_code: int,
    final_url: str,
    title: str | None,
    html: str,
    extracted_text: str,
) -> str | None:
    """Return a lock/unreadable reason if the page is gated or unreadable, else None."""
    if status_code == 401:
        return "HTTP 401 Unauthorized"
    if status_code == 403:
        return "HTTP 403 Forbidden"

    lower_html = html.lower()
    has_password_input = 'type="password"' in lower_html or "type='password'" in lower_html
    parsed_path = urlparse(final_url).path
    combined_text = f"{title or ''} {extracted_text}".strip()
    words = extracted_text.split()

    if has_password_input and (_LOGIN_URL_RE.search(parsed_path) or _LOGIN_TEXT_RE.search(combined_text) or len(words) < 60):
        return "login form detected"

    if _LOGIN_URL_RE.search(parsed_path) and len(words) < 60:
        return "redirected to login page"

    if _LOGIN_TEXT_RE.search(combined_text) and len(words) < 80:
        return "login wall detected"

    if _PAYWALL_TEXT_RE.search(combined_text) and len(words) < 120:
        return "paywall detected"

    stripped = re.sub(r"\s+", "", extracted_text)
    if len(stripped) < _MIN_READABLE_CHARS or len(words) < _MIN_READABLE_WORDS:
        return "near-empty or unreadable extracted text"

    return None


@dataclass
class CleanedPage:
    url: str
    final_url: str
    title: str | None
    markdown: str
    raw_tokens: int
    clean_tokens: int
    source_date: str | None = None
    locked_reason: str | None = None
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


def _table_to_markdown(table_tag) -> str:
    """Convert an HTML <table> into a clean Markdown table."""
    rows = _expand_table_grid(table_tag)
    if not rows:
        return ""
    col_count = max(len(r) for r in rows)
    norm_rows = [r + [""] * (col_count - len(r)) for r in rows]
    header = "| " + " | ".join(norm_rows[0]) + " |"
    sep = "| " + " | ".join(["---"] * col_count) + " |"
    body = ["| " + " | ".join(r) + " |" for r in norm_rows[1:]]
    return "\n".join([header, sep, *body])


def _extract_structured_markdown(soup: BeautifulSoup) -> str:
    """Extract headings, paragraphs, lists, and tables from main content in order."""
    work = BeautifulSoup(str(soup), "html.parser")
    for noise in work.find_all(["script", "style", "noscript", "nav", "footer", "aside"]):
        noise.decompose()

    root = work.find("main") or work.find("article") or work.body or work
    blocks: list[str] = []
    seen_tables: set[int] = set()

    for el in root.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "table", "p", "pre", "li"]):
        if el.name != "table" and el.find_parent("table") is not None:
            continue
        if el.name == "table":
            if id(el) in seen_tables:
                continue
            seen_tables.add(id(el))
            tbl = _table_to_markdown(el)
            if tbl:
                blocks.append(tbl)
        elif el.name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            txt = el.get_text(" ", strip=True)
            if txt:
                blocks.append(f"{'#' * int(el.name[1])} {txt}")
        elif el.name == "pre":
            txt = el.get_text("\n", strip=True)
            if txt:
                blocks.append(f"```\n{txt}\n```")
        elif el.name == "li":
            txt = el.get_text(" ", strip=True)
            if txt:
                blocks.append(f"- {txt}")
        else:
            txt = el.get_text(" ", strip=True)
            if txt:
                blocks.append(txt)

    return "\n\n".join(blocks)


def clean_html(
    html: str,
    final_url: str,
    url: str = "",
    warnings: list[str] | None = None,
    status_code: int = 200,
) -> CleanedPage:
    """Extract title, date, and clean Markdown (with intact tables) from raw HTML."""
    all_warnings = list(warnings or [])
    raw_tokens = count_tokens(html)

    if status_code in {401, 403}:
        reason = detect_locked_page(status_code, final_url, None, "", "")
        all_warnings.append(f"page is locked or unreadable: {reason}")
        return CleanedPage(
            url=url or final_url,
            final_url=final_url,
            title=None,
            markdown="",
            raw_tokens=raw_tokens,
            clean_tokens=0,
            locked_reason=reason,
            warnings=all_warnings,
        )

    clean_source_html = strip_hidden_html(html)
    soup = BeautifulSoup(clean_source_html, "html.parser")
    raw_title = soup.title.get_text(" ", strip=True) if soup.title else None
    title, title_inj_warnings = (
        sanitize_prompt_injection(raw_title, page_context=raw_title) if raw_title else (None, [])
    )

    markdown = (
        trafilatura.extract(
            clean_source_html,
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

    structured_md = _extract_structured_markdown(soup)
    if not markdown.strip():
        markdown = structured_md
    elif structured_md:
        # Preserve tables/headings when Trafilatura strips most of a dense reference page
        has_tables = "| --- |" in structured_md
        if (has_tables and "| --- |" not in markdown) or (
            len(markdown) < len(structured_md) * 0.45 and len(structured_md) > 300
        ):
            markdown = structured_md

    markdown, body_inj_warnings = sanitize_prompt_injection(markdown, page_context=title or "")
    all_warnings.extend(title_inj_warnings)
    for w in body_inj_warnings:
        if w not in all_warnings:
            all_warnings.append(w)

    source_date = extract_source_date(clean_source_html)

    locked_reason = detect_locked_page(status_code, final_url, title, html, markdown)
    if locked_reason:
        all_warnings.append(f"page is locked or unreadable: {locked_reason}")
        markdown = ""
    else:
        for marker_warn in detect_outdated_markers(title or "", markdown[:3000]):
            all_warnings.append(f"outdated source: {marker_warn}")

    clean_tokens = count_tokens(markdown)

    if _JS_PAGINATION_RE.search(html) and clean_tokens < 250:
        all_warnings.append(
            "Page may contain dynamic JavaScript content or hidden/paginated replies not present in raw HTML."
        )

    return CleanedPage(
        url=url or final_url,
        final_url=final_url,
        title=title,
        markdown=markdown,
        raw_tokens=raw_tokens,
        clean_tokens=clean_tokens,
        source_date=source_date,
        locked_reason=locked_reason,
        warnings=all_warnings,
        published_date=source_date,
    )
