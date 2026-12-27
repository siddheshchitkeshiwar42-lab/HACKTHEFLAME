"""Multi-hop retrieval: one evidence slot per fact, never one global top-k."""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field

import httpx
from bs4 import BeautifulSoup

API = "https://en.wikipedia.org/w/api.php"
STOP = set(
    "the a an of in on at to and or was is were did for by with when who what which how".split()
)


def _headers() -> dict[str, str]:
    ua = os.getenv("AGENTSEEK_USER_AGENT", "AgentSeek/0.1 (research-bot@agentseek.example)")
    return {"User-Agent": ua}


@dataclass
class Slot:
    id: str
    query: str  # may contain {h1}: filled from an earlier slot
    must: list[str] = field(default_factory=list)  # ANY of these words must appear
    kind: str = "text"  # "date" | "number" | "text"
    depends_on: list[str] = field(default_factory=list)


@dataclass
class Chunk:
    url: str
    title: str
    heading: str
    text: str

    def render(self) -> str:
        return f"[{self.title} > {self.heading}] {self.text} ({self.url})"


def tokens(s: str) -> int:
    try:
        import tiktoken

        return len(tiktoken.get_encoding("cl100k_base").encode(s))
    except Exception:
        return len(s) // 4 + 1


def words(s: str) -> list[str]:
    return [w for w in re.findall(r"\w+", s.lower()) if w not in STOP]


def clean(node) -> str:
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def chunk_html(html: str, url: str, title: str, size: int = 90) -> list[Chunk]:
    """Keep infobox rows, tables, lists and lead. Every chunk carries its page title."""
    soup = BeautifulSoup(html, "html.parser")
    for n in soup.select("style,script,sup.reference,.navbox,.reflist,.mw-editsection"):
        n.decompose()
    out: list[Chunk] = []
    for box in soup.select("table.infobox"):
        section = ""
        for tr in box.find_all("tr"):
            th, td = tr.find("th", recursive=False), tr.find("td", recursive=False)
            if th and td:
                label = f"{section} {clean(th)}".strip()
                out.append(Chunk(url, title, "Infobox", f"{label}: {clean(td)}"))
            elif th:
                section = clean(th)
        box.decompose()
    heading = "Lead"
    buf: list[str] = []

    def flush() -> None:
        if buf:
            out.append(Chunk(url, title, heading, " ".join(buf)))
            buf.clear()

    for el in soup.find_all(["h2", "h3", "p", "li", "tr", "figcaption"]):
        if el.name in ("h2", "h3"):
            flush()
            heading = clean(el)
            continue
        if el.name != "tr" and el.find_parent("table"):
            continue
        text = (
            " | ".join(clean(c) for c in el.find_all(["th", "td"]))
            if el.name == "tr"
            else clean(el)
        )
        if not text:
            continue
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
            if buf and len(" ".join(buf + [sent]).split()) > size:
                flush()
            buf.append(sent)
        flush()
    return out


def bm25(query: str, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
    docs = [words(f"{c.title} {c.heading} {c.text}") for c in chunks]
    if not docs:
        return []
    avg = sum(map(len, docs)) / len(docs) or 1
    df = Counter(w for d in docs for w in set(d))
    scored = []
    for c, d in zip(chunks, docs):
        tf = Counter(d)
        s = sum(
            math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5))
            * tf[w]
            * (k1 + 1)
            / (tf[w] + k1 * (1 - b + b * len(d) / avg))
            for w in set(words(query))
            if tf[w]
        )
        scored.append((s, c))
    return sorted(scored, key=lambda x: -x[0])


def satisfies(slot: Slot, chunk: Chunk) -> bool:
    """Cheap gate: does this chunk look like it holds the needed fact?"""
    hay = f"{chunk.heading} {chunk.text}".lower()
    if slot.must and not any(m.lower() in hay for m in slot.must):
        return False
    if slot.kind == "date":
        return bool(re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", chunk.text))
    if slot.kind == "number":
        return bool(re.search(r"\d", chunk.text))
    return True


def wiki_pages(query: str, n: int = 3):
    with httpx.Client(headers=_headers(), timeout=20.0) as cx:
        r = cx.get(
            API,
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": n,
                "format": "json",
            },
        )
        r.raise_for_status()
        for hit in r.json().get("query", {}).get("search", []):
            p = cx.get(
                API,
                params={
                    "action": "parse",
                    "page": hit["title"],
                    "prop": "text",
                    "redirects": 1,
                    "format": "json",
                    "formatversion": 2,
                },
            )
            p.raise_for_status()
            url = "https://en.wikipedia.org/wiki/" + hit["title"].replace(" ", "_")
            yield url, hit["title"], p.json()["parse"]["text"]


def gather(slot: Slot, fetch=wiki_pages, keep: int = 3) -> list[Chunk]:
    """Read pages one at a time; stop as soon as the slot is satisfied."""
    pool: list[Chunk] = []
    good: list[Chunk] = []
    for url, title, html in fetch(slot.query):
        from .precise import chunk_page  # local import avoids a cycle

        pool += chunk_page(html, url, title)
        good = [
            c
            for s, c in bm25(f"{slot.query} {' '.join(slot.must)}", pool)
            if s > 0 and satisfies(slot, c)
        ]
        if good:
            break
    return good[:keep]


def pack(found: dict[str, list[Chunk]], budget: int) -> tuple[str, int]:
    """Round 1 gives every slot its best chunk; later rounds spend what is left."""
    out: list[str] = []
    seen: set[str] = set()
    used = 0
    for rank in range(3):
        for sid, chunks in found.items():
            if rank >= len(chunks):
                continue
            line = chunks[rank].render()
            cost = tokens(line)
            if line in seen or (rank > 0 and used + cost > budget):
                continue
            seen.add(line)
            used += cost
            out.append(f"{sid}: {line}")
    return "\n".join(out), used


def retrieve(slots: list[Slot], resolve=None, fetch=wiki_pages, budget: int = 1200) -> dict:
    """resolve(slot, chunks) -> the bridge value as a string (LLM or infobox lookup)."""
    found: dict[str, list[Chunk]] = {}
    values: dict[str, str] = {}
    missing: list[str] = []
    needed = {d for s in slots for d in s.depends_on}
    for s in slots:  # slots are listed in dependency order
        if any(d not in values for d in s.depends_on):
            missing.append(s.id)
            continue
        query = s.query.format(**values)
        must = [m.format(**values) for m in s.must]
        resolved_slot = Slot(s.id, query, must, s.kind, list(s.depends_on))
        chunks = gather(resolved_slot, fetch)
        if not chunks:
            missing.append(s.id)
            continue
        found[s.id] = chunks
        if s.id in needed and resolve:
            v = resolve(resolved_slot, chunks)
            if v and any(v.lower() in c.text.lower() for c in chunks):  # no invented bridges
                values[s.id] = v
    text, used = pack(found, budget)
    return {
        "evidence": text,
        "returned_tokens": used,
        "missing": missing,
        "evidence_status": "insufficient" if missing else "sufficient",
    }

