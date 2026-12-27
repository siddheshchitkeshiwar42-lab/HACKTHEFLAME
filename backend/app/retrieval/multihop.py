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


_MULTIHOP_DETECT_RE = re.compile(
    r"\b("
    r"named\s+(?:after|for)|namesake|"
    r"how\s+old\s+was|how\s+many\s+years?\s+(?:separate|apart|after|before|between)|"
    r"years?\s+separate|difference\s+in\s+years?|"
    r"co-?laureate|laureates?|"
    r"birth\s+year|born\s+in|founding\s+year|founded\s+in|"
    r"designer\s+of|architect\s+of|founder\s+of"
    r")\b",
    re.IGNORECASE,
)

_BRIDGE_CUE_RE = re.compile(
    r"(?:named\s+(?:after|for)|namesake\s+is|designed\s+by|architect\s+(?:was|is)|"
    r"founded\s+by|founder\s+(?:was|is)|discovered\s+by)\s+"
    r"([A-Z][a-z]+(?:\s+(?:[A-Z][a-z]+|de|da|von|van|of|le|la|du|[A-Z]\.)){1,3})"
)

_SPLIT_CLAUSE_RE = re.compile(
    r"\s*(?:;\s*|\bwhen\b|\band\s+the\b|\band\s+its\b|\band\s+how\b|\bwhile\b|\bbefore\b|\bafter\b)\s*",
    re.IGNORECASE,
)

_COMMON_LEADING = {
    "what", "when", "where", "which", "who", "whom", "whose", "how",
    "did", "does", "was", "were", "is", "are", "the", "a", "an",
    "compare", "find", "give", "calculate", "compute", "determine",
    "check", "tell", "me", "state", "old", "many", "years", "separate",
}


def is_multihop_query(query: str) -> bool:
    """Return True if a query looks like a multi-hop chain requiring 2+ pages."""
    q = query.strip()
    if not q:
        return False
    if _MULTIHOP_DETECT_RE.search(q):
        return True
    # Two distinct capitalized clauses connected by "and the" / "when" / ";"
    parts = [p.strip() for p in _SPLIT_CLAUSE_RE.split(q) if len(p.strip().split()) >= 3]
    if len(parts) >= 2 and all(re.search(r"[A-Z][a-z]{2,}", p) for p in parts[:2]):
        return True
    return False


def _clean_slot_query(clause: str) -> str:
    cleaned = re.sub(r"[?!.,:;()\"']+", " ", clause)
    tokens_list = cleaned.split()
    while tokens_list and tokens_list[0].lower() in _COMMON_LEADING:
        tokens_list.pop(0)
    return " ".join(tokens_list[:10]).strip()


def _slot_kind(text: str) -> str:
    tl = text.lower()
    if any(k in tl for k in ("year", "born", "birth", "died", "death", "found", "open", "launch", "dedicat", "prize", "when", "old")):
        return "date"
    if any(k in tl for k in ("how many", "count", "number", "length", "population", "age")):
        return "number"
    return "text"


def _slot_must(text: str) -> list[str]:
    tl = text.lower()
    out: list[str] = []
    for cue, stem in (
        ("born", "born"),
        ("birth", "born"),
        ("found", "found"),
        ("open", "open"),
        ("launch", "launch"),
        ("dedicat", "dedicat"),
        ("named", "named"),
        ("designer", "design"),
        ("architect", "architect"),
        ("nobel", "nobel"),
        ("prize", "prize"),
        ("laureate", "laureate"),
        ("award", "award"),
        ("built", "built"),
        ("complet", "complet"),
    ):
        if cue in tl and stem not in out:
            out.append(stem)
    return out[:4]


def decompose_slots(query: str, max_slots: int = 3) -> list[Slot]:
    """Split a multi-hop query into ordered evidence slots without hard-coding tasks."""
    raw_parts = [p.strip() for p in _SPLIT_CLAUSE_RE.split(query) if len(p.strip().split()) >= 2]
    if not raw_parts:
        raw_parts = [query.strip()]

    slots: list[Slot] = []
    seen_q: set[str] = set()
    for part in raw_parts:
        sq = _clean_slot_query(part)
        if not sq or len(sq.split()) < 2:
            continue
        key = sq.lower()
        if key in seen_q:
            continue
        seen_q.add(key)
        slots.append(
            Slot(
                id=f"s{len(slots) + 1}",
                query=sq,
                must=_slot_must(part),
                kind=_slot_kind(part),
            )
        )
        if len(slots) >= max_slots:
            break

    # Fallback: if splitting left fewer than 2 slots, extract distinct capitalized entity phrases.
    if len(slots) < 2:
        entities = re.findall(
            r"\b[A-Z][a-z]+(?:\s+(?:of|the|de|da|von|van|d['’])?[A-Z]?[a-z]+){0,3}\b",
            query,
        )
        for ent in entities:
            ent_clean = _clean_slot_query(ent)
            if not ent_clean or ent_clean.lower() in seen_q or len(ent_clean) < 4:
                continue
            seen_q.add(ent_clean.lower())
            slots.append(
                Slot(
                    id=f"s{len(slots) + 1}",
                    query=ent_clean,
                    must=_slot_must(query),
                    kind=_slot_kind(query),
                )
            )
            if len(slots) >= max_slots:
                break

    return slots


def extract_bridge_entity(chunks: list[Chunk]) -> str | None:
    """Extract a bridge proper-name entity ONLY if literally present in fetched chunks."""
    for c in chunks:
        m = _BRIDGE_CUE_RE.search(c.text)
        if m:
            candidate = m.group(1).strip(" .,;:")
            if candidate and candidate.lower() in c.text.lower() and candidate.lower() not in c.title.lower():
                return candidate
    return None


@dataclass
class MultiHopHit:
    slot_id: str
    url: str
    title: str
    snippet: str
    why: str
    query: str


def find_multihop_hits(
    query: str,
    fetch=wiki_pages,
    max_slots: int = 3,
) -> list[MultiHopHit]:
    """Resolve one real source URL per multi-hop slot in chain order."""
    if not is_multihop_query(query):
        return []
    slots = decompose_slots(query, max_slots=max_slots)
    if not slots:
        return []

    hits: list[MultiHopHit] = []
    seen_urls: set[str] = set()
    bridge_candidates: list[str] = []

    for slot in slots:
        try:
            chunks = gather(slot, fetch=fetch, keep=2)
        except Exception:
            continue
        if not chunks:
            continue
        best_chunk = next((c for c in chunks if c.url not in seen_urls), chunks[0])
        if best_chunk.url not in seen_urls:
            seen_urls.add(best_chunk.url)
            fact_snippet = best_chunk.text[:280]
            why = f"[{slot.id}] {best_chunk.title}: {fact_snippet}"[:300]
            hits.append(
                MultiHopHit(
                    slot_id=slot.id,
                    url=best_chunk.url,
                    title=f"{best_chunk.title} — Wikipedia",
                    snippet=fact_snippet,
                    why=why,
                    query=slot.query,
                )
            )
        if len(hits) < max_slots:
            bridge = extract_bridge_entity(chunks)
            if bridge and bridge.lower() not in {b.lower() for b in bridge_candidates}:
                bridge_candidates.append(bridge)

    # Follow at most 1 bridge entity discovered literally in fetched text if slot budget remains.
    for bridge in bridge_candidates:
        if len(hits) >= max_slots:
            break
        b_slot = Slot(
            id=f"s{len(hits) + 1}",
            query=bridge,
            must=[],
            kind=_slot_kind(query),
        )
        try:
            chunks = gather(b_slot, fetch=fetch, keep=2)
        except Exception:
            continue
        if not chunks:
            continue
        best_chunk = next((c for c in chunks if c.url not in seen_urls), None)
        if best_chunk is not None:
            seen_urls.add(best_chunk.url)
            fact_snippet = best_chunk.text[:280]
            hits.append(
                MultiHopHit(
                    slot_id=b_slot.id,
                    url=best_chunk.url,
                    title=f"{best_chunk.title} — Wikipedia",
                    snippet=fact_snippet,
                    why=f"[{b_slot.id}] Bridge {bridge}: {fact_snippet}"[:300],
                    query=b_slot.query,
                )
            )

    return hits


def slot_query_for_page(full_query: str, title: str | None, url: str) -> str:
    """For multi-hop questions, narrow /inspect's ranking query to the slot matching this page."""
    if not full_query.strip() or not is_multihop_query(full_query):
        return full_query
    slots = decompose_slots(full_query, max_slots=4)
    if len(slots) < 2:
        return full_query
    hay = f"{title or ''} {url.replace('_', ' ')}".lower()
    hay_words = set(words(hay))
    best_slot: Slot | None = None
    best_overlap = 0
    for s in slots:
        sw = set(words(s.query))
        overlap = len(sw & hay_words)
        if overlap > best_overlap:
            best_overlap = overlap
            best_slot = s
    if best_slot is not None and best_overlap > 0:
        must_part = " ".join(best_slot.must)
        return f"{best_slot.query} {must_part}".strip()
    return full_query

