"""Single-fact retrieval: trusted source, table-aware chunks, smallest answer."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .multihop import Chunk, bm25, chunk_html, tokens

SOURCES = {  # task type -> hosts allowed to support the answer
    "http_spec": ["rfc-editor.org", "httpwg.org"],
    "us_filing": ["sec.gov"],
    "ca_census": ["statcan.gc.ca", "wikipedia.org"],
    "us_census": ["census.gov", "wikipedia.org"],
    "sports": ["olympics.com", "fifa.com", "wikipedia.org"],
}


def allowed(url: str, kind: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in SOURCES.get(kind, []))


def txt(n) -> str:
    return re.sub(r"\s+", " ", n.get_text(" ", strip=True)).strip()


def table_rows(soup: BeautifulSoup, url: str, title: str) -> list[Chunk]:
    """One chunk per data row, each carrying caption, column names and row label."""
    out: list[Chunk] = []
    for t in soup.find_all("table"):
        if "infobox" in (t.get("class") or []) or t.find("table"):
            continue
        cap = txt(t.caption) if t.caption else ""
        prev = t.find_previous(["h1", "h2", "h3", "h4", "p"])
        context = cap or (txt(prev)[:120] if prev else "Table")
        head: list[str] = []
        section = ""
        for tr in t.find_all("tr"):
            cells = tr.find_all(["th", "td"], recursive=False)
            vals = [txt(c) for c in cells]
            filled = [v for v in vals if v and v != "$"]
            if not filled:
                continue
            years = all(re.fullmatch(r"(19|20)\d\d", v) for v in filled)
            if all(c.name == "th" for c in cells) or years:
                head = filled
                continue
            if len(filled) == 1:  # "Current assets:" style sub-heading
                section = filled[0]
                continue
            label, rest = filled[0], filled[1:]
            names = head[-len(rest) :] if len(head) >= len(rest) else []
            pairs = [f"{n}={v}" for n, v in zip(names, rest)] if names else rest
            out.append(Chunk(url, title, context, f"{section} {label}: {'; '.join(pairs)}".strip()))
        t.decompose()
    return out


def chunk_page(html: str, url: str, title: str) -> list[Chunk]:
    soup = BeautifulSoup(html, "html.parser")
    for n in soup.select("style,script,sup.reference,.navbox,.reflist"):
        n.decompose()
    pre = [
        Chunk(url, title, "Text", " ".join(p.split()))  # RFC and plain-text pages
        for block in soup.find_all("pre")
        for p in re.split(r"\n\s*\n", block.get_text())
        if len(p.split()) > 5
    ]
    for block in soup.find_all("pre"):
        block.decompose()
    rows = table_rows(soup, url, title)  # removes data tables, keeps infoboxes
    return rows + pre + chunk_html(str(soup), url, title)


def best(
    query: str,
    chunks: list[Chunk],
    labels: tuple[str, ...] | list[str] = (),
    require: tuple[str, ...] | list[str] = (),
    max_tokens: int = 300,
    top: int = 1,
) -> dict:
    """labels: other wordings of the fact. require: words that ALL must appear."""
    ok = [
        c
        for c in chunks
        if all(r.lower() in f"{c.heading} {c.text}".lower() for r in require)
    ]
    q = f"{query} {' '.join(labels)}"
    scored = [
        (s + 5 * any(lbl.lower() in c.text.lower() for lbl in labels), c)
        for s, c in bm25(q, ok)
    ]
    scored.sort(key=lambda x: -x[0])
    out: list[str] = []
    used = 0
    for s, c in scored:
        line = c.render()
        if s <= 0 or len(out) == top or used + tokens(line) > max_tokens:
            break
        out.append(line)
        used += tokens(line)
    return {
        "evidence": "\n".join(out),
        "returned_tokens": used,
        "evidence_status": "sufficient" if out else "insufficient",
    }

