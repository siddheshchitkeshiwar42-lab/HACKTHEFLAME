"""Search provider integration for Tavily and Exa."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx

TAVILY_URL = "https://api.tavily.com/search"
EXA_URL = "https://api.exa.ai/search"
SEARCH_TIMEOUT_S = 15.0

_HIGH_TRUST_HOSTS = (
    "docs.",
    "developer.",
    "peps.python.org",
    "sqlite.org",
    "arxiv.org",
    "github.com",
    "wikipedia.org",
    "ietf.org",
    "w3.org",
)


@dataclass
class RawSearchHit:
    title: str
    url: str
    snippet: str
    published_date: str | None
    trust_score: float
    why_it_fits: str


def _compute_trust_score(url: str, raw_score: float | None = None) -> float:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    score = 0.55 if parsed.scheme == "https" else 0.35

    if host.endswith((".gov", ".edu")) or any(host.startswith(p) or host == p for p in _HIGH_TRUST_HOSTS):
        score += 0.30
    elif host.endswith((".org", ".io", ".dev")):
        score += 0.15

    if raw_score is not None:
        score = min(1.0, score + min(0.15, max(0.0, float(raw_score) * 0.15)))

    return round(min(1.0, score), 2)


def _build_why_it_fits(url: str, role: str, freshness: str, published_date: str | None) -> str:
    host = urlparse(url).hostname or "source"
    parts = [f"Matched {host}"]
    if role:
        parts.append(f"for {role}")
    if published_date:
        parts.append(f"(published {published_date[:10]})")
    elif freshness and freshness != "any":
        parts.append(f"(freshness: {freshness})")
    return " ".join(parts)


def _freshness_to_days(freshness: str) -> int | None:
    f = freshness.strip().lower()
    mapping = {
        "day": 1,
        "24h": 1,
        "week": 7,
        "7d": 7,
        "month": 30,
        "30d": 30,
        "year": 365,
        "365d": 365,
    }
    return mapping.get(f)


def _search_tavily(
    query: str,
    api_key: str,
    max_results: int,
    role: str,
    freshness: str,
) -> list[RawSearchHit]:
    payload: dict[str, object] = {
        "api_key": api_key,
        "query": f"{query} {role}".strip() if role else query,
        "max_results": max_results,
        "search_depth": "basic",
    }
    days = _freshness_to_days(freshness)
    if days is not None:
        payload["days"] = days

    with httpx.Client(timeout=SEARCH_TIMEOUT_S) as client:
        resp = client.post(TAVILY_URL, json=payload)
        resp.raise_for_status()
        data = resp.json()

    hits: list[RawSearchHit] = []
    for item in data.get("results", [])[:max_results]:
        url = item.get("url", "")
        if not url:
            continue
        pub_date = item.get("published_date")
        snippet = (item.get("content") or "").strip()[:320]
        hits.append(
            RawSearchHit(
                title=(item.get("title") or url).strip(),
                url=url,
                snippet=snippet,
                published_date=pub_date,
                trust_score=_compute_trust_score(url, item.get("score")),
                why_it_fits=_build_why_it_fits(url, role, freshness, pub_date),
            )
        )
    return hits


def _search_exa(
    query: str,
    api_key: str,
    max_results: int,
    role: str,
    freshness: str,
) -> list[RawSearchHit]:
    payload: dict[str, object] = {
        "query": f"{query} {role}".strip() if role else query,
        "numResults": max_results,
        "contents": {"text": {"maxCharacters": 320}},
    }
    days = _freshness_to_days(freshness)
    if days is not None:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        payload["startPublishedDate"] = cutoff

    with httpx.Client(timeout=SEARCH_TIMEOUT_S) as client:
        resp = client.post(
            EXA_URL,
            headers={"x-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()

    hits: list[RawSearchHit] = []
    for item in data.get("results", [])[:max_results]:
        url = item.get("url", "")
        if not url:
            continue
        pub_date = item.get("publishedDate")
        snippet = (item.get("text") or "").strip()[:320]
        hits.append(
            RawSearchHit(
                title=(item.get("title") or url).strip(),
                url=url,
                snippet=snippet,
                published_date=pub_date,
                trust_score=_compute_trust_score(url, item.get("score")),
                why_it_fits=_build_why_it_fits(url, role, freshness, pub_date),
            )
        )
    return hits


def search_web(
    query: str,
    role: str = "",
    freshness: str = "any",
    max_results: int = 5,
) -> tuple[str, list[RawSearchHit]]:
    """Search using the configured provider (Tavily or Exa)."""
    if not query.strip():
        raise ValueError("Search query must not be empty")

    provider = os.getenv("SEARCH_PROVIDER", "auto").strip().lower()
    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    exa_key = os.getenv("EXA_API_KEY", "").strip()

    if provider == "auto":
        if tavily_key:
            provider = "tavily"
        elif exa_key:
            provider = "exa"
        else:
            raise RuntimeError(
                "No search API key configured. Set TAVILY_API_KEY or EXA_API_KEY in backend/.env."
            )

    if provider == "tavily":
        if not tavily_key:
            raise RuntimeError("SEARCH_PROVIDER=tavily but TAVILY_API_KEY is not set.")
        return "tavily", _search_tavily(query, tavily_key, max_results, role, freshness)

    if provider == "exa":
        if not exa_key:
            raise RuntimeError("SEARCH_PROVIDER=exa but EXA_API_KEY is not set.")
        return "exa", _search_exa(query, exa_key, max_results, role, freshness)

    raise ValueError(f"Unsupported SEARCH_PROVIDER: {provider!r} (expected 'tavily', 'exa', or 'auto')")
