"""Search provider integration for Tavily, Exa, and benchmark test-site search."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.extraction.dates import detect_outdated_markers, normalize_iso_date
from app.extraction.fetcher import fetch_html
from app.extraction.sanitizer import sanitize_prompt_injection, strip_hidden_html
from app.search.bias import (
    detect_bias_signals,
    is_comparison_query,
    is_likely_official_site,
    is_official_fact_query,
)

TAVILY_URL = "https://api.tavily.com/search"
EXA_URL = "https://api.exa.ai/search"
SEARCH_TIMEOUT_S = 15.0
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")

_HIGH_TRUST_HOSTS = (
    "docs.",
    "developer.",
    "peps.python.org",
    "sqlite.org",
    "arxiv.org",
    "github.com",
    "wikipedia.org",
    "ietf.org",
    "rfc-editor.org",
    "iana.org",
    "w3.org",
    "sec.gov",
    "go.dev",
    "djangoproject.com",
    "ruby-lang.org",
    "aclanthology.org",
    "postgresql.org",
    "supremecourt.gov",
    "law.cornell.edu",
)

_ROLE_KEYWORDS: dict[str, str] = {
    "finance": "pricing billing free tier cost monthly",
    "engineering": "limits memory cpu quotas architecture",
    "security": "isolation encryption kms sandbox security",
}

_PRERELEASE_RE = re.compile(r"\b(rc\d*|beta\d*|alpha\d*|preview|patch)\b", re.IGNORECASE)
_INITIAL_RELEASE_RE = re.compile(
    r"\b(initial release|first released|first stable|first ship|not a patch|not release candidates)\b",
    re.IGNORECASE,
)


def _expand_query_for_role(query: str, role: str | None) -> str:
    if not role:
        return query
    role_lower = role.lower()
    extras = [kw for key, kw in _ROLE_KEYWORDS.items() if key in role_lower]
    if extras:
        return f"{query} {' '.join(extras)}".strip()
    return f"{query} {role}".strip()


def _release_adjustment(url: str, title: str, query: str) -> float:
    if not _INITIAL_RELEASE_RE.search(query):
        return 0.0
    haystack = f"{url} {title}"
    if _PRERELEASE_RE.search(haystack):
        return -0.2
    if re.search(r"release[-_ ]?notes|announce|releases/", haystack, re.IGNORECASE):
        return 0.1
    return 0.0


@dataclass
class RawSearchHit:
    title: str
    url: str
    snippet: str
    published_date: str | None
    trust_score: float
    why_it_fits: str
    bias_warnings: list[str] | None = None


_RECENCY_QUERY_RE = re.compile(
    r"\b(latest|current|currently|newest|most recent|updated|now|today|effective|revised|after amendments?)\b",
    re.IGNORECASE,
)
_PAST_YEAR_RE = re.compile(r"\b(19\d{2}|20[0-2]\d)\b")
_VERSION_RE = re.compile(r"\b(v?\d+\.\d+(?:\.\d+)?|v\d+)\b", re.IGNORECASE)
_QUERY_STOPWORDS = {
    "the", "and", "for", "with", "what", "which", "latest", "current", "currently",
    "newest", "recent", "most", "how", "when", "does", "from", "into", "updated",
    "now", "today", "effective", "revised",
}


def is_recency_query(query: str, freshness: Any = None) -> bool:
    """Return True when freshness is requested or the query asks for latest/current."""
    if _freshness_to_days(freshness) is not None:
        return True
    if _PAST_YEAR_RE.search(query) or _VERSION_RE.search(query):
        return False
    return bool(_RECENCY_QUERY_RE.search(query))


def extract_target_year_or_version(query: str) -> tuple[str | None, str | None]:
    ym = _PAST_YEAR_RE.search(query)
    vm = _VERSION_RE.search(query)
    return (ym.group(1) if ym else None, vm.group(1).lower() if vm else None)


def _infer_ranking_date(hit: RawSearchHit) -> str | None:
    """Use published_date, or extract a YYYY-MM-DD / YYYY from title/snippet/url for ranking only."""
    if hit.published_date:
        return hit.published_date
    text = f"{hit.title} {hit.snippet} {hit.url}"
    m_full = re.search(r"\b(19\d{2}|20[0-2]\d)-\d{2}-\d{2}\b", text)
    if m_full:
        return m_full.group(0)
    years = [int(y) for y in re.findall(r"\b(19\d{2}|20[0-2]\d)\b", text)]
    if years:
        return f"{max(years)}-01-01"
    return None


def _recency_bonus(published_date: str | None) -> float:
    """Return 0.0..0.55 based on age; unknown dates get 0.0."""
    if not published_date:
        return 0.0
    try:
        pub = datetime.strptime(published_date[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        age_days = max(0.0, (datetime.now(timezone.utc) - pub).total_seconds() / 86400.0)
        if age_days <= 30:
            return 0.55
        if age_days <= 180:
            return 0.42
        if age_days <= 365:
            return 0.30
        if age_days <= 730:
            return 0.15
        return 0.0
    except Exception:
        return 0.0


def rank_by_freshness_and_relevance(
    hits: list[RawSearchHit],
    query: str,
    freshness: Any = None,
    max_results: int = 10,
    role: str | None = None,
) -> tuple[list[RawSearchHit], list[str]]:
    """Rank by relevance + recency (or past year/version) and flag deprecated pages."""
    query_terms = [
        t for t in re.findall(r"[a-z0-9_]+", query.lower())
        if len(t) >= 2 and t not in _QUERY_STOPWORDS
    ]
    role_terms = (
        [t for t in re.findall(r"[a-z0-9_]+", role.lower()) if len(t) >= 2 and t not in _QUERY_STOPWORDS]
        if role
        else []
    )
    q_set = set(query_terms)
    r_set = set(role_terms)
    target_year, target_version = extract_target_year_or_version(query)
    want_recency = is_recency_query(query, freshness)
    warnings: list[str] = []

    scored: list[tuple[float, int, RawSearchHit]] = []
    for idx, hit in enumerate(hits):
        hay_tokens = set(re.findall(r"[a-z0-9_]+", f"{hit.title} {hit.snippet}".lower()))
        rel = (len(q_set & hay_tokens) / len(q_set)) if q_set else 0.5
        role_rel = (len(r_set & hay_tokens) / len(r_set)) if r_set else 0.0
        score = rel + (role_rel * 0.35) + (hit.trust_score * 0.25)

        if target_year or target_version:
            hay_str = f"{hit.title} {hit.snippet} {hit.url} {hit.published_date or ''}".lower()
            matched_target = False
            if target_year and target_year in hay_str:
                matched_target = True
            if target_version and target_version in hay_str:
                matched_target = True
            if matched_target:
                score += 0.60
        elif want_recency and rel > 0.0:
            # Scale recency by relevance so an unrelated new page cannot win
            rank_date = _infer_ranking_date(hit)
            score += _recency_bonus(rank_date) * min(1.0, rel * 1.5)

        if hit.bias_warnings and is_comparison_query(query):
            score -= 0.50

        outdated_reasons = detect_outdated_markers(hit.title, hit.snippet)
        if outdated_reasons:
            reason_str = "; ".join(outdated_reasons)
            score -= 0.45
            warnings.append(f"outdated source ({hit.url}): {reason_str}")
            if "outdated" not in hit.why_it_fits.lower():
                hit.why_it_fits = f"{hit.why_it_fits} [warning: {reason_str}]"[:300]

        scored.append((score, -idx, hit))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored[:max_results]], warnings


def _normalize_date(raw: Any) -> str | None:
    return normalize_iso_date(raw)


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


def _build_why_it_fits(url: str, role: str | None, freshness: Any, published_date: str | None) -> str:
    host = urlparse(url).hostname or "source"
    parts = [f"Matched {host}"]
    if role:
        parts.append(f"for {role}")
    if published_date:
        parts.append(f"(published {published_date})")
    elif freshness and freshness != "any":
        parts.append(f"(freshness: {freshness})")
    return " ".join(parts)[:300]


def _freshness_to_days(freshness: str | dict[str, Any] | None) -> int | None:
    if not freshness:
        return None
    if isinstance(freshness, dict):
        days = freshness.get("max_age_days")
        return int(days) if isinstance(days, int) and days > 0 else None
    f = str(freshness).strip().lower()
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


def apply_bias_adjustment(
    hits: list[RawSearchHit],
    query: str,
) -> tuple[list[RawSearchHit], list[str]]:
    """Flag biased sources with warnings and rank them lower on comparison queries."""
    comparison = is_comparison_query(query)
    official_fact = is_official_fact_query(query)
    warnings: list[str] = []

    scored: list[tuple[float, int, RawSearchHit]] = []
    for idx, hit in enumerate(hits):
        reasons = detect_bias_signals(hit.url, hit.title, hit.snippet)
        is_official = official_fact and is_likely_official_site(hit.url, query)

        # Do not penalise an official site for facts it is the authority on (e.g. its own pricing/docs)
        if is_official:
            hit.bias_warnings = []
            rank_score = hit.trust_score
        else:
            hit.bias_warnings = reasons
            if reasons:
                reason_str = "; ".join(reasons)
                warnings.append(f"possibly biased source ({hit.url}): {reason_str}")
                if "bias:" not in hit.why_it_fits:
                    hit.why_it_fits = f"{hit.why_it_fits} [warning: {reason_str}]"[:300]
            if comparison and reasons:
                # Penalise flagged pages on "best"/comparison queries so independent sources rank higher
                penalty = min(0.6, 0.25 * len(reasons))
                hit.trust_score = round(max(0.05, hit.trust_score - penalty), 2)
                rank_score = hit.trust_score - 0.5
            else:
                rank_score = hit.trust_score

        scored.append((rank_score, -idx, hit))

    if comparison:
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)

    adjusted = [item[2] for item in scored]
    for hit in adjusted:
        clean_title, t_warn = sanitize_prompt_injection(hit.title, page_context=hit.title)
        clean_snip, s_warn = sanitize_prompt_injection(hit.snippet, page_context=hit.title)
        hit.title = clean_title
        hit.snippet = clean_snip
        for w in t_warn + s_warn:
            warnings.append(f"injection warning ({hit.url}): {w}")

    return adjusted, warnings


def _search_site_url(
    search_url: str,
    query: str,
    max_results: int,
    role: str | None,
    freshness: Any,
    account: dict[str, Any] | None = None,
) -> list[RawSearchHit]:
    """Search a benchmark test-site search_url by fetching and ranking its links."""
    sep = "&" if "?" in search_url else "?"
    target_url = f"{search_url}{sep}q={quote_plus(query)}"
    fetched = fetch_html(target_url, account=account)
    soup = BeautifulSoup(strip_hidden_html(fetched.html), "html.parser")

    query_terms = set(re.findall(r"[a-z0-9_]+", query.lower()))
    role_terms = set(re.findall(r"[a-z0-9_]+", role.lower())) if role else set()
    seen_urls: set[str] = set()
    scored_hits: list[tuple[float, RawSearchHit]] = []

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if not href or href.startswith("#"):
            continue
        abs_url = urljoin(fetched.final_url, href)
        parsed = urlparse(abs_url)
        if parsed.scheme not in {"http", "https"} or abs_url in seen_urls:
            continue
        seen_urls.add(abs_url)

        title = anchor.get_text(" ", strip=True) or abs_url
        parent_text = anchor.parent.get_text(" ", strip=True) if anchor.parent else title
        snippet = parent_text[:300]
        haystack = set(re.findall(r"[a-z0-9_]+", f"{title} {snippet}".lower()))
        overlap = len(query_terms & haystack) / max(1, len(query_terms))
        role_overlap = (len(role_terms & haystack) / len(role_terms)) if role_terms else 0.0
        combined_overlap = overlap + (role_overlap * 0.5)
        scored_hits.append(
            (
                combined_overlap,
                RawSearchHit(
                    title=title,
                    url=abs_url,
                    snippet=snippet,
                    published_date=None,
                    trust_score=round(min(1.0, 0.7 + overlap * 0.25), 2),
                    why_it_fits=_build_why_it_fits(abs_url, role, freshness, None),
                ),
            )
        )

    scored_hits.sort(key=lambda item: item[0], reverse=True)
    return [hit for _, hit in scored_hits[: min(max_results, 10)]]


def _search_tavily(
    query: str,
    api_key: str,
    max_results: int,
    role: str | None,
    freshness: Any,
) -> list[RawSearchHit]:
    payload: dict[str, object] = {
        "api_key": api_key,
        "query": _expand_query_for_role(query, role),
        "max_results": min(max_results, 10),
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
    for item in data.get("results", [])[: min(max_results, 10)]:
        url = item.get("url", "")
        if not url:
            continue
        pub_date = _normalize_date(item.get("published_date"))
        snippet = (item.get("content") or "").strip()[:300]
        title = (item.get("title") or url).strip()
        trust = round(min(1.0, max(0.0, _compute_trust_score(url, item.get("score")) + _release_adjustment(url, title, query))), 2)
        hits.append(
            RawSearchHit(
                title=title,
                url=url,
                snippet=snippet,
                published_date=pub_date,
                trust_score=trust,
                why_it_fits=_build_why_it_fits(url, role, freshness, pub_date),
            )
        )
    return hits


def _search_exa(
    query: str,
    api_key: str,
    max_results: int,
    role: str | None,
    freshness: Any,
) -> list[RawSearchHit]:
    payload: dict[str, object] = {
        "query": _expand_query_for_role(query, role),
        "numResults": min(max_results, 10),
        "contents": {"text": {"maxCharacters": 300}},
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
    for item in data.get("results", [])[: min(max_results, 10)]:
        url = item.get("url", "")
        if not url:
            continue
        pub_date = _normalize_date(item.get("publishedDate"))
        snippet = (item.get("text") or "").strip()[:300]
        title = (item.get("title") or url).strip()
        trust = round(min(1.0, max(0.0, _compute_trust_score(url, item.get("score")) + _release_adjustment(url, title, query))), 2)
        hits.append(
            RawSearchHit(
                title=title,
                url=url,
                snippet=snippet,
                published_date=pub_date,
                trust_score=trust,
                why_it_fits=_build_why_it_fits(url, role, freshness, pub_date),
            )
        )
    return hits


def search_web(
    query: str,
    role: str | None = "",
    freshness: str | dict[str, Any] | None = None,
    max_results: int = 10,
    source: dict[str, Any] | None = None,
    account: dict[str, Any] | None = None,
) -> tuple[str, list[RawSearchHit]]:
    """Search using benchmark source.search_url, Tavily, or Exa."""
    if not query.strip():
        raise ValueError("Search query must not be empty")

    candidate_limit = (
        min(20, max(max_results * 2, max_results + 5))
        if is_recency_query(query, freshness)
        else max_results
    )

    if source and isinstance(source, dict) and source.get("search_url"):
        return "site", _search_site_url(
            str(source["search_url"]),
            query=query,
            max_results=candidate_limit,
            role=role,
            freshness=freshness,
            account=account,
        )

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
        return "tavily", _search_tavily(query, tavily_key, candidate_limit, role, freshness)

    if provider == "exa":
        if not exa_key:
            raise RuntimeError("SEARCH_PROVIDER=exa but EXA_API_KEY is not set.")
        return "exa", _search_exa(query, exa_key, candidate_limit, role, freshness)

    raise ValueError(f"Unsupported SEARCH_PROVIDER: {provider!r} (expected 'tavily', 'exa', or 'auto')")
