"""Return requested table rows with every value paired to its own column header."""

from __future__ import annotations

import re
from bs4 import BeautifulSoup

SYMBOL = {"", "$", "%", ")", "€", "£"}


def norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def grid(table) -> list[tuple[dict[int, tuple[tuple[int, int], str]], bool]]:
    """Each position holds (source_cell_id, text), so a colspan is never counted twice."""
    out = []
    carry: dict[int, tuple[tuple[tuple[int, int], str], int]] = {}
    for r, tr in enumerate(t for t in table.find_all("tr") if t.find_parent("table") is table):
        row: dict[int, tuple[tuple[int, int], str]] = {}
        col = 0
        tags = tr.find_all(["td", "th"], recursive=False)
        for k, tag in enumerate(tags):
            while col in carry and carry[col][1] >= r:
                row[col] = carry[col][0]
                col += 1
            for x in tag.select("sup, style, script"):
                x.decompose()
            item = ((r, k), " ".join(tag.get_text(" ", strip=True).split()))
            width, height = (
                max(1, min(20, int(re.sub(r"\D", "", str(tag.get(a, 1))) or 1)))
                for a in ("colspan", "rowspan")
            )
            for _ in range(width):
                row[col] = item
                if height > 1:
                    carry[col] = (item, r + height - 1)
                col += 1
        for c, (item, last) in list(carry.items()):
            if last >= r:
                row.setdefault(c, item)
        if any(t for _, t in row.values()):
            out.append((row, bool(tags) and all(t.name == "th" for t in tags)))
    return out


def is_header(row: dict[int, tuple[tuple[int, int], str]], th: bool) -> bool:
    texts = [t for _, (_, t) in sorted(row.items()) if t not in SYMBOL]
    first = row.get(0, (None, ""))[1]
    dated = bool(texts) and all(
        re.search(r"(19|20)\d\d|^[A-Z][a-z]+\.? \d{1,2},?$", t) for t in texts
    )
    return th or (not first and dated)


def parse(table):
    rows = grid(table)
    n = 0
    while n < len(rows) - 1 and is_header(*rows[n]):
        n += 1
    heads: dict[int, list[str]] = {}
    for row, _ in rows[:n]:
        for c, (_, t) in row.items():
            if t and t not in heads.setdefault(c, []):
                heads[c].append(t)
    return {c: " ".join(v) for c, v in heads.items()}, [r for r, _ in rows[n:]]


def table_pairs(html: str, query: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    ticked = {norm(x) for x in re.findall(r"`([^`]+)`", query) if norm(x)}
    q = f" {norm(query)} "
    q_lower = query.lower()
    want_overall = any(w in q_lower for w in ("overall", "final standings", "full tournament"))
    penalize_realloc = "reallocation" in q_lower and "not" in q_lower

    best = None
    for table in soup.find_all("table"):
        if table.find("table"):
            continue
        cls = " ".join(table.get("class") or []).lower()
        if any(skip in cls for skip in ("navbox", "sidebar", "metadata", "mbox", "toc", "vertical-navbox")):
            continue
        if table.find_parent(class_=re.compile(r"navbox|sidebar|metadata", re.I)) is not None:
            continue

        heads, body = parse(table)
        hits: list[tuple[str, str]] = []
        for row in body:
            cols = sorted(row)
            label_col = next(
                (
                    c
                    for c in cols
                    if norm(row[c][1])
                    and len(row[c][1]) <= 90
                    and (
                        norm(row[c][1]) in ticked
                        if ticked
                        else f" {norm(row[c][1])} " in q
                    )
                    and re.search(r"[a-z]", norm(row[c][1]))
                ),
                None,
            )
            if label_col is None:
                continue
            label_id, label = row[label_col]
            values: list[str] = []
            seen = {label_id}
            for c in cols:
                ident, text = row[c]
                if c <= label_col or ident in seen or text in SYMBOL:
                    continue
                seen.add(ident)
                span = [k for k in cols if row[k][0] == ident]
                head = next((heads[k] for k in span if k in heads), "")
                values.append(f"{head}: {text}" if head else text)
            if values:
                hits.append((label, f"{label} — " + "; ".join(values)))
        if not hits:
            continue

        everything = norm(table.get_text(" "))
        title = table.find_previous(["h1", "h2", "h3", "h4"])
        title_text = title.get_text(" ", strip=True) if title else ""
        meta_lower = f"{title_text} {' '.join(heads.values())}".lower()

        overall_adj = 1 if (want_overall and any(k in meta_lower for k in ("overall", "medal table", "final standings"))) else 0
        if penalize_realloc and "reallocation" in meta_lower:
            overall_adj -= 2

        score = (
            len({norm(h[0]) for h in hits}),
            ("total assets" in everything) - ("operating activities" in everything) + overall_adj,
            len(heads),
        )
        if best is None or score > best[0]:
            unit = table.find_previous(string=re.compile(r"in (millions|thousands|billions)", re.I))
            context = [
                x
                for x in (
                    title_text or None,
                    unit and " ".join(str(unit).split())[:120],
                )
                if x
            ]
            best = (score, "\n".join(context + [h[1] for h in hits]))
    return best[1] if best else None

