"""Pick the few sentences most likely to decide a claim, from the majority opinion or spec."""

from __future__ import annotations

import math
import re
from bs4 import BeautifulSoup

STOP = set(
    """a an the of in on at to and or for from by with is are was were be been that this it its as
does do can give answer claim brief filing cites cite exact sentence quote opinion majority about
decides supported contradicted which who what their them they""".split()
)
CUES = re.compile(
    r"\b(we (therefore )?(hold|conclude)|there is no|no (constitutional )?right|cannot|"
    r"can not|must|shall|no official|inherently|not only|lazily|evaluated|eagerly|"
    r"read in (the )?context|entire patent|effective assistance|fair trial|used against)\b",
    re.I,
)
ABBR = re.compile(r"\b(v|U\.S|F\.\dd|F|S\.Ct|Mr|Mrs|No|Inc|Corp|Co|Cir|Fed|Id|e\.g|i\.e|J|cf|Ed|pp?)\.$")
SIGNED = r"^\W*(MR\.|Mr\.)?\s*(CHIEF )?(JUSTICE )?[A-Z][A-Za-z'\-]+,?[^.]{0,80}?"
SEPARATE = re.compile(SIGNED + r"(dissenting|concurring)")
START = re.compile(r"delivered the opinion of the Court", re.I)
PAGE_MARKER = re.compile(r"\[\s*\d+\s+U\.S\.\s+\d+(?:\s*,\s*\d+)*\s*\]")


def _clean_markers(text: str) -> str:
    return " ".join(PAGE_MARKER.sub(" ", text).split())


def majority_only(paragraphs: list[str]) -> list[str]:
    """Drop the syllabus (before the authorship line) and separate opinions (after it)."""
    for i, p in enumerate(paragraphs):
        if START.search(p):
            paragraphs = paragraphs[i:]
            break
    for i, p in enumerate(paragraphs):
        if i and len(p) < 300 and SEPARATE.search(p):
            return paragraphs[:i]
    return paragraphs


def sentences(text: str) -> list[str]:
    cleaned = _clean_markers(text)
    parts = re.split(r"(?<=[.?!][\"”])\s+|(?<=[.?!])\s+(?=[\"“'(\[]?[A-Z])", cleaned)
    out: list[str] = []
    for part in parts:
        if out and ABBR.search(out[-1]):
            out[-1] += " " + part
        elif part:
            out.append(part)
    return out


def stems(text: str) -> set[str]:
    return {w[:6] for w in re.findall(r"[a-z0-9_]+", text.lower()) if w not in STOP and len(w) > 2}


def claim_slice(paragraphs: list[str], query: str, top: int = 4, opinion: bool = True) -> str | None:
    """Return up to `top` candidate sentences, each with its neighbours, in source order."""
    if opinion:
        paragraphs = majority_only(paragraphs)
    sents = [s for p in paragraphs for s in sentences(p)]
    if not sents:
        return None
    bags = [stems(s) for s in sents]
    q = stems(query)
    if not q:
        return None
    idf = {t: math.log(1 + len(sents) / (1 + sum(t in b for b in bags))) for t in q}
    scored: list[tuple[float, int]] = []
    for i, bag in enumerate(bags):
        s = sum(idf[t] for t in q & bag) / (1 + len(bag) / 40)
        if s:
            if CUES.search(sents[i]):
                s *= 1.5
            scored.append((s, i))
    if not scored:
        return None
    best = sorted(scored, reverse=True)[:top]
    keep = sorted({j for _, i in best for j in (i - 1, i, i + 1) if 0 <= j < len(sents)})
    if not keep:
        return None
    out = sents[keep[0]]
    for a, b in zip(keep, keep[1:]):
        out += (" " if b == a + 1 else "\n[...]\n") + sents[b]
    return out


def html_claim_slice(html: str, query: str, top: int = 4, opinion: bool = True) -> str | None:
    """Extract clean paragraphs from an opinion/spec HTML page and return the deciding sentences."""
    soup = BeautifulSoup(html, "html.parser")
    for x in soup.select("script, style, nav, footer, header, noscript, sup"):
        x.decompose()
    paragraphs: list[str] = []
    for el in soup.find_all(["p", "li", "dt", "dd"]):
        text = " ".join(el.get_text(" ", strip=True).split())
        if len(text) >= 20:
            paragraphs.append(text)
    if not paragraphs:
        raw_text = soup.get_text("\n", strip=True)
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", raw_text) if len(p.strip()) >= 20]
    return claim_slice(paragraphs, query, top=top, opinion=opinion)

