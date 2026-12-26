"""BM25 section ranking for inspect() and open()."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rank_bm25 import BM25Okapi

from app.retrieval.splitter import Section

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*|[a-z0-9]+")
_SUBTOKEN_RE = re.compile(r"[a-z0-9]+")
_HEADING_BOOST = 3


@dataclass
class RankedSection:
    section: Section
    score: float


def _tokenize(text: str) -> list[str]:
    lower = text.lower()
    tokens = _TOKEN_RE.findall(lower)
    # Keep both compound tokens (e.g. utf-16be, 10-k, 3.12) and split parts for BM25
    extras = [
        part
        for tok in tokens
        if any(sep in tok for sep in ("-", ".", "_"))
        for part in _SUBTOKEN_RE.findall(tok)
        if part != tok
    ]
    return tokens + extras


def rank_sections(sections: list[Section], query: str) -> list[RankedSection]:
    """Rank sections against a query using BM25 with heading-path boosting."""
    if not sections:
        return []

    query_tokens = _tokenize(query)
    if not query_tokens:
        return [RankedSection(section=sec, score=0.0) for sec in sections]

    corpus: list[list[str]] = []
    for sec in sections:
        heading_tokens = _tokenize(" ".join(sec.heading_path))
        body_tokens = _tokenize(sec.text)
        doc_tokens = (heading_tokens * _HEADING_BOOST) + body_tokens
        corpus.append(doc_tokens if doc_tokens else [""])

    bm25 = BM25Okapi(corpus)
    raw_scores = bm25.get_scores(query_tokens)

    # Fallback term-overlap fraction when BM25 IDF collapses (e.g. 1-2 sections)
    query_set = set(query_tokens)
    ranked: list[RankedSection] = []
    for sec, raw_score, doc_tokens in zip(sections, raw_scores, corpus):
        score = max(0.0, float(raw_score))
        if score == 0.0 and query_set:
            overlap = len(query_set & set(doc_tokens))
            if overlap > 0:
                score = round(overlap / len(query_set) * 0.1, 4)
        ranked.append(RankedSection(section=sec, score=round(score, 4)))

    ranked.sort(key=lambda item: item.score, reverse=True)
    return ranked
