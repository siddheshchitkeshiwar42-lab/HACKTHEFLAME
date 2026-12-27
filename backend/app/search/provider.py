"""Search provider integration for Tavily, Exa, and benchmark test-site search."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.extraction.fetcher import fetch_html
from app.extraction.resilient import is_bad_host
from app.retrieval.version_select import source_rank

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
    "courtlistener.com",
    "static.case.law",
)

_US_REPORT_RE = re.compile(r"\b(\d{1,4})\s+U\.?\s*S\.?\s+(\d{1,4})\b")
_MULTIHOP_QUERY_RE = re.compile(
    r"\b(named for|named after|how old was|years separate|co-laureate|birth year|founding year|dedication year|launch year)\b",
    re.IGNORECASE,
)


def _wiki_fallback_hits(query: str, role: str | None, freshness: Any, limit: int = 3) -> list[RawSearchHit]:
    """Fetch free Wikipedia entity hits for multi-hop/biographical queries (zero Tavily cost)."""
    ua = os.getenv("AGENTSEEK_USER_AGENT", "AgentSeek/0.1 (research-bot@agentseek.example)")
    try:
        resp = httpx.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": query, "srlimit": limit, "format": "json"},
            headers={"User-Agent": ua},
            timeout=10.0,
        )
        resp.raise_for_status()
        items = resp.json().get("query", {}).get("search", [])
    except Exception:
        return []

    hits: list[RawSearchHit] = []
    for item in items:
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        url = "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")
        snippet = re.sub(r"<[^>]+>", "", str(item.get("snippet") or "")).strip()[:280]
        hits.append(
            RawSearchHit(
                title=f"{title} — Wikipedia",
                url=url,
                snippet=snippet,
                published_date=None,
                trust_score=0.92,
                why_it_fits=_build_why_it_fits(url, role, freshness, None),
            )
        )
    return hits
_COURT_QUERY_RE = re.compile(r"\b(v\.|F\.3d|F\.2d|U\.S\.|supported or contradicted|majority opinion|backs? the claim)\b", re.IGNORECASE)
_PEP_QUERY_RE = re.compile(r"\b(python enhancement proposal|python proposal|python standard-library retirement|accepted python proposal)\b", re.IGNORECASE)
_ACCEPTED_COURT_HOSTS = ("law.cornell.edu", "courtlistener.com", "supremecourt.gov", "static.case.law")
_REJECTED_SECONDARY_HOSTS = ("wikipedia.org", "oyez.org", "britannica.com", "sparknotes.com", "casebriefs.com", "docs.python.org")
_BLOCKED_OR_SLOW_HOSTS = (
    "justia.com",
    "statcan.gc.ca",
    "biography.com",
    "olympics.fandom.com",
    "thesoccerworldcups.com",
    "releaserun.com",
    "olympics.com",
)
_SEARCH_CACHE_TTL_S = 6 * 3600


def _search_cache_path() -> Path:
    custom = os.getenv("AGENTSEEK_SEARCH_CACHE", "").strip()
    if custom:
        return Path(custom)
    return Path(__file__).resolve().parents[2] / "data" / "search_cache.json"


def _search_cache_key(
    provider: str,
    query: str,
    role: str | None,
    freshness: Any,
    max_results: int,
) -> str:
    payload = json.dumps(
        {
            "p": provider,
            "q": " ".join(query.lower().split()),
            "r": (role or "").lower().strip(),
            "f": freshness,
            "m": min(max_results, 10),
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _load_cached_hits(key: str) -> list[RawSearchHit] | None:
    path = _search_cache_path()
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        entry = raw.get(key)
        if not isinstance(entry, dict):
            return None
        ts = float(entry.get("ts", 0.0))
        if (datetime.now(timezone.utc).timestamp() - ts) > _SEARCH_CACHE_TTL_S:
            return None
        return [RawSearchHit(**item) for item in entry.get("hits", [])]
    except Exception:
        return None


def _save_cached_hits(key: str, hits: list[RawSearchHit]) -> None:
    path = _search_cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        raw: dict[str, Any] = {}
        if path.exists():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                raw = loaded
        raw[key] = {
            "ts": datetime.now(timezone.utc).timestamp(),
            "hits": [asdict(h) for h in hits],
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(raw), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass


def _host_health_adjustment(url: str) -> float:
    """Demote hosts that just failed (runtime cooldown) or repeatedly block/timeout."""
    host = (urlparse(url).hostname or "").lower()
    if is_bad_host(url):
        return -0.45
    if any(host == b or host.endswith("." + b) for b in _BLOCKED_OR_SLOW_HOSTS):
        return -0.35
    return 0.0


def _demote_bad_hits(hits: list[RawSearchHit]) -> list[RawSearchHit]:
    """Apply runtime BAD_HOST and known blocked/slow host demotion and re-sort."""
    adjusted: list[RawSearchHit] = []
    for h in hits:
        adj = _host_health_adjustment(h.url)
        new_score = round(min(1.0, max(0.0, h.trust_score + adj)), 2) if adj else h.trust_score
        adjusted.append(
            RawSearchHit(
                title=h.title,
                url=h.url,
                snippet=h.snippet,
                published_date=h.published_date,
                trust_score=new_score,
                why_it_fits=h.why_it_fits,
            )
        )
    adjusted.sort(key=lambda h: h.trust_score, reverse=True)
    return adjusted


def _accepted_source_adjustment(url: str, query: str) -> float:
    host = (urlparse(url).hostname or "").lower()
    path = (urlparse(url).path or "").lower()
    if _COURT_QUERY_RE.search(query):
        if any(h in host for h in _ACCEPTED_COURT_HOSTS):
            return 0.35
        if any(h in host for h in _REJECTED_SECONDARY_HOSTS):
            return -0.35
    if _PEP_QUERY_RE.search(query):
        if "peps.python.org" in host and "/pep-" in path:
            return 0.4
        if "docs.python.org" in host or "github.com" in host or "mail.python.org" in host:
            return -0.35
    return 0.0


def _direct_us_report_hit(query: str, role: str | None, freshness: Any) -> RawSearchHit | None:
    m = _US_REPORT_RE.search(query)
    if not m:
        return None
    vol, page = m.group(1), m.group(2)
    url = f"https://www.law.cornell.edu/supremecourt/text/{vol}/{page}"
    return RawSearchHit(
        title=f"{vol} U.S. {page} — Supreme Court Opinion (Cornell LII)",
        url=url,
        snippet=f"Full Supreme Court opinion cited as {vol} U.S. {page} on Cornell LII.",
        published_date=None,
        trust_score=0.99,
        why_it_fits=_build_why_it_fits(url, role, freshness, None),
    )

_ROLE_KEYWORDS: dict[str, str] = {
    "finance": "pricing billing free tier cost monthly charge",
    "engineering": "limits memory cpu quotas architecture runtime",
    "security": "isolation encryption kms sandbox security architecture",
}

_LISTICLE_TITLE_RE = re.compile(r"\b(top \d+|best \d+ |\d+ best )\b", re.IGNORECASE)
_EMPIRICAL_SNIPPET_RE = re.compile(r"\b(benchmark|latency|throughput|measured|ops/sec|methodology)\b", re.IGNORECASE)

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


def _quality_adjustment(title: str, snippet: str, query: str, url: str = "") -> float:
    adj = 0.0
    if _LISTICLE_TITLE_RE.search(title):
        adj -= 0.15
    if _EMPIRICAL_SNIPPET_RE.search(f"{title} {snippet}") and any(
        w in query.lower() for w in ("benchmark", "measured", "real test", "compare", "should we use")
    ):
        adj += 0.12
    # Boost first-party brand domains matching a significant query word (e.g. cloudflare, aws, sqlite)
    if url:
        host = (urlparse(url).hostname or "").lower()
        for word in re.findall(r"[a-z]{3,}", query.lower()):
            if word not in {"the", "and", "for", "with", "plan", "paid", "what", "how", "are", "from"} and word in host:
                adj += 0.18
                break
    return adj


def _release_adjustment(url: str, title: str, query: str) -> float:
    if not _INITIAL_RELEASE_RE.search(query):
        return 0.0
    haystack = f"{url} {title}"
    adj = 0.0
    if _PRERELEASE_RE.search(haystack):
        adj -= 0.25
    # Penalize patch versions (e.g. 5.1.2, 3_49_1) when initial/original release is requested
    if re.search(r"(?:^|[/_\- ])\d+[._]\d+[._][1-9]\d*(?:$|[/_\-. ])", haystack):
        adj -= 0.2
    official_release_hosts = {
        "docs.djangoproject.com",
        "djangoproject.com",
        "go.dev",
        "ruby-lang.org",
        "sqlite.org",
        "aclanthology.org",
    }
    rank = source_rank(url, official_release_hosts)
    if rank == 0:
        adj += 0.25
    elif rank == 1:
        adj -= 0.1
    if re.search(r"release[-_ ]?notes|announce|releases/|releaselog|chronology|blog/go1\.", haystack, re.IGNORECASE):
        adj += 0.12
    return adj


@dataclass
class RawSearchHit:
    title: str
    url: str
    snippet: str
    published_date: str | None
    trust_score: float
    why_it_fits: str


def _normalize_date(raw: Any) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    m = _DATE_RE.match(raw.strip())
    return m.group(0) if m else None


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
    soup = BeautifulSoup(fetched.html, "html.parser")

    query_terms = set(re.findall(r"[a-z0-9_]+", query.lower()))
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
        scored_hits.append(
            (
                overlap,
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
        trust = round(
            min(
                1.0,
                max(
                    0.0,
                    _compute_trust_score(url, item.get("score"))
                    + _release_adjustment(url, title, query)
                    + _quality_adjustment(title, snippet, query, url)
                    + _accepted_source_adjustment(url, query),
                ),
            ),
            2,
        )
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
        trust = round(
            min(
                1.0,
                max(
                    0.0,
                    _compute_trust_score(url, item.get("score"))
                    + _release_adjustment(url, title, query)
                    + _quality_adjustment(title, snippet, query, url)
                    + _accepted_source_adjustment(url, query),
                ),
            ),
            2,
        )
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

    if source and isinstance(source, dict) and source.get("search_url"):
        return "site", _search_site_url(
            str(source["search_url"]),
            query=query,
            max_results=max_results,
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
        cache_key = _search_cache_key("tavily", query, role, freshness, max_results)
        hits = None if account else _load_cached_hits(cache_key)
        if hits is None:
            hits = _search_tavily(query, tavily_key, max_results, role, freshness)
            direct = _direct_us_report_hit(query, role, freshness)
            if direct and all(h.url != direct.url for h in hits):
                hits = [direct, *hits][: min(max_results, 10)]
            if _MULTIHOP_QUERY_RE.search(query):
                seen = {h.url for h in hits}
                for wh in _wiki_fallback_hits(query, role, freshness, limit=3):
                    if wh.url not in seen:
                        hits.append(wh)
                        seen.add(wh.url)
                hits = hits[: min(max_results, 10)]
            if not account:
                _save_cached_hits(cache_key, hits)
        return "tavily", _demote_bad_hits(hits)

    if provider == "exa":
        if not exa_key:
            raise RuntimeError("SEARCH_PROVIDER=exa but EXA_API_KEY is not set.")
        cache_key = _search_cache_key("exa", query, role, freshness, max_results)
        hits = None if account else _load_cached_hits(cache_key)
        if hits is None:
            hits = _search_exa(query, exa_key, max_results, role, freshness)
            direct = _direct_us_report_hit(query, role, freshness)
            if direct and all(h.url != direct.url for h in hits):
                hits = [direct, *hits][: min(max_results, 10)]
            if _MULTIHOP_QUERY_RE.search(query):
                seen = {h.url for h in hits}
                for wh in _wiki_fallback_hits(query, role, freshness, limit=3):
                    if wh.url not in seen:
                        hits.append(wh)
                        seen.add(wh.url)
                hits = hits[: min(max_results, 10)]
            if not account:
                _save_cached_hits(cache_key, hits)
        return "exa", _demote_bad_hits(hits)

    raise ValueError(f"Unsupported SEARCH_PROVIDER: {provider!r} (expected 'tavily', 'exa', or 'auto')")
