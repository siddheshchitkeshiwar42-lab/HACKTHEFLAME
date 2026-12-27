"""Return the smallest evidence that answers a query: header + matching table row(s),
or the best prose paragraph(s). No task IDs, answers or URLs are hard-coded."""

from __future__ import annotations

import re
from bs4 import BeautifulSoup

STOP = set(
    "the a an of in on at to and or for from what was is are how many much give answer "
    "use not per as its it that this with by do does did which who where when than rather "
    "only single table row column line page source under".split()
)
NUM = re.compile(r"^[\s$€£()\-+–—−]*\d[\d,.\s%()]*(\[\w+\])?$")
_TABLE_HINT_RE = re.compile(
    r"\b(table|row|column|line|balance sheet|assets|goodwill|deferred|inventory|inventories|"
    r"property|plant|equipment|medal|bronze|silver|gold|total|standings|goals|gf|ga|"
    r"population|census|increase|mibenum|registry|numeric|storage|bytes)\b",
    re.IGNORECASE,
)


def words(text: str) -> list[str]:
    out: list[str] = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w not in STOP:
            out.append(w[:-1] if len(w) > 3 and w.endswith("s") else w)
    return out


def clean(cell) -> str:
    for x in cell.select("sup, style, script"):
        x.decompose()
    return " ".join(cell.get_text(" ", strip=True).split())


def grid(table) -> list[tuple[list[str], bool]]:
    """Rows of (cells, is_header) with rowspan/colspan expanded."""
    rows: list[tuple[list[str], bool]] = []
    carry: dict[int, tuple[str, int]] = {}
    for tr in table.find_all("tr"):
        if tr.find_parent("table") is not table:
            continue
        cells: list[str] = []
        col = 0
        tags = tr.find_all(["td", "th"], recursive=False)
        for tag in tags + [None]:
            while col in carry:
                text, left = carry.pop(col)
                cells.append(text)
                if left > 1:
                    carry[col] = (text, left - 1)
                col += 1
            if tag is None:
                break
            text = clean(tag)

            def _span(k: str, _tag=tag) -> int:
                return max(1, min(20, int(re.sub(r"\D", "", str(_tag.get(k, 1))) or 1)))

            colspan = _span("colspan")
            rowspan = _span("rowspan")
            for _ in range(colspan):
                cells.append(text)
                if rowspan > 1:
                    carry[col] = (text, rowspan - 1)
                col += 1
        if any(cells):
            rows.append((cells, bool(tags) and all(t.name == "th" for t in tags)))
    return rows


def split_header(rows: list[tuple[list[str], bool]]):
    """Header = leading rows that are all <th>, or have no label and only dates/years."""
    i = 0
    while i < len(rows) - 1:
        cells, th = rows[i]
        data = [c for c in cells[1:] if c]
        dated = all(re.search(r"(19|20)\d\d", c) for c in data)
        if not (th or (not cells[0] and data and dated)):
            break
        i += 1
    return [r[0] for r in rows[:i]], rows[i:]


def tidy(cells: list[str]) -> list[str]:
    """Drop currency/bracket-only cells and colspan duplicates of labels."""
    out: list[str] = []
    prev = None
    for c in cells:
        if c in ("", "$", ")", "%"):
            continue
        if c == prev and not NUM.match(c):
            continue
        out.append(c)
        prev = c
    return out


def label_score(cell: str, q: dict) -> float:
    """How completely a cell's words appear in the query. Longer exact labels win."""
    lw = words(cell)
    if not lw or NUM.match(cell):
        return 0.0
    hit = sum(w in q for w in lw) / len(lw)
    if hit < 0.99:
        return hit * 0.5
    raw_words = " ".join(words(q["_raw"]))
    phrase = " ".join(lw) in raw_words
    return 1.0 + 0.1 * len(lw) + (0.5 if phrase else 0.0)


def context_of(table) -> list[str]:
    cap = table.find("caption")
    head = table.find_previous(["h1", "h2", "h3", "h4"])
    unit = table.find_previous(string=re.compile(r"in (millions|thousands|billions)", re.I))
    parts = [
        head and clean(head),
        cap and clean(cap),
        unit and " ".join(str(unit).split())[:120],
    ]
    return [p for p in dict.fromkeys(parts) if p]


def prefers_table(query: str) -> bool:
    return bool(_TABLE_HINT_RE.search(query))


def table_slice(html: str, query: str, max_rows: int = 4) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    q: dict = {w: 1 for w in words(query)}
    q["_raw"] = query
    q_lower = query.lower()
    want_overall = any(w in q_lower for w in ("overall", "final standings", "full tournament"))
    penalize_realloc = "reallocation" in q_lower and "not" in q_lower

    best = None
    for table in soup.find_all("table"):
        if table.find("table"):  # skip layout wrappers
            continue
        # Skip navigation/sidebar/footer/infobox helper tables (e.g. Wikipedia navboxes)
        cls = " ".join(table.get("class") or []).lower()
        if any(skip in cls for skip in ("navbox", "sidebar", "metadata", "mbox", "toc", "vertical-navbox")):
            continue
        if table.find_parent(class_=re.compile(r"navbox|sidebar|metadata", re.I)) is not None:
            continue
        rows = grid(table)
        if len(rows) < 2:
            continue
        header, body = split_header(rows)
        ctx = context_of(table)
        meta_text = " ".join(ctx + [c for h in header for c in h])
        meta = set(words(meta_text))
        table_score = sum(w in q for w in meta) / 10.0

        # Boost overall/final standings tables and penalize reallocation tables when requested
        ml = meta_text.lower()
        if want_overall and any(k in ml for k in ("overall", "final standings", "medal table")):
            table_score += 0.45
        if penalize_realloc and "reallocation" in ml:
            table_score -= 0.8
        # Prefer richer data tables with multiple numeric columns (medal/standings/balance sheets)
        if len(body) >= 5 and len(header) >= 1:
            table_score += 0.1

        section = ""
        found = []
        for cells, _ in body:
            shown = tidy(cells)
            if not shown:
                continue
            if len(shown) == 1:  # e.g. "Current assets:"
                section = shown[0]
                continue
            score = max((label_score(c, q) for c in shown if len(c) <= 90), default=0.0)
            if score >= 1.0:
                score += 0.05 * sum(w in q for w in words(section))
                found.append((score, len(found), section, shown))
        if not found:
            continue
        found.sort(key=lambda f: (-f[0], f[1]))
        total = found[0][0] + table_score
        if best is None or total > best[0]:
            best = (total, ctx, header, found)

    if best is None:
        return None
    _, ctx, header, found = best

    # Keep every requested label (e.g. two countries), drop weaker partial labels.
    picked = []
    seen: list[set[str]] = []
    for _score, order, section, cells in found:
        label = next((c for c in cells if label_score(c, q) >= 1.0), cells[0])
        lw = set(words(label))
        if any(lw <= s for s in seen):
            continue
        seen.append(lw)
        picked.append((order, section, cells))
        if len(picked) == max_rows:
            break

    lines = list(ctx)
    lines += [" | ".join(tidy(h)) for h in header if tidy(h)]
    for _, section, cells in sorted(picked, key=lambda p: p[0]):
        lines.append((f"[{section}] " if section else "") + " | ".join(cells))
    return "\n".join(lines)


def prose_slice(paragraphs: list[str], query: str, max_chars: int = 1400) -> str | None:
    """Best-matching paragraphs in source order, within a budget."""
    q = set(words(query))
    if not q:
        return None
    # Extra boost for rare/identifier tokens (e.g. SETTINGS_MAX_FRAME_SIZE, 203, 9113)
    id_terms = {t.lower() for t in re.findall(r"\b[A-Z][A-Z0-9_]{3,}\b", query)}
    scored: list[tuple[float, int]] = []
    for i, p in enumerate(paragraphs):
        pw = words(p)
        if not pw:
            continue
        pl = p.lower()
        id_hits = sum(1 for t in id_terms if t in pl)
        s = (len(q & set(pw)) + id_hits * 1.5) / (1.0 + len(pw) / 120.0)
        if s > 0:
            scored.append((s, i))
    if not scored:
        return None
    scored.sort(reverse=True)
    top = scored[0][0]
    keep: list[int] = []
    size = 0
    for s, i in scored:
        if (keep and s < 0.45 * top) or (keep and size + len(paragraphs[i]) > max_chars):
            continue
        keep.append(i)
        size += len(paragraphs[i])
    return "\n\n".join(paragraphs[i] for i in sorted(keep))


def html_prose_slice(html: str, query: str, max_chars: int = 1400) -> str | None:
    """Extract readable paragraphs/preformatted RFC blocks from HTML and return best slice."""
    soup = BeautifulSoup(html, "html.parser")
    for x in soup.select("script, style, nav, footer, header, noscript"):
        x.decompose()
    blocks: list[str] = []
    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "dt", "dd"]):
        text = " ".join(el.get_text(" ", strip=True).split())
        if len(text) >= 25:
            blocks.append(text)
    if not blocks:
        raw_text = soup.get_text("\n", strip=True)
        blocks = [p.strip() for p in re.split(r"\n{2,}", raw_text) if len(p.strip()) >= 25]
    return prose_slice(blocks, query, max_chars=max_chars)
