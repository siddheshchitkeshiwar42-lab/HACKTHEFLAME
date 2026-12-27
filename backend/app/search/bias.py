"""Domain-agnostic bias & promotional signal detection for search and inspect."""

from __future__ import annotations

import re
from urllib.parse import urlparse

_AFFILIATE_RE = re.compile(
    r"\b(affiliate|sponsored|paid partnership|commission|promo code|discount code|"
    r"partner link|referral link|we may earn|earn a commission)\b",
    re.IGNORECASE,
)
_AFFILIATE_URL_RE = re.compile(r"[?&](ref|aff|tag|utm_source=affiliate)=", re.IGNORECASE)

_SALES_RE = re.compile(
    r"\b(buy now|limited time offer|sign up today|book a demo|start your free trial|"
    r"get started free|why we(?:'re| are) #1|unbeatable|game-?changing)\b",
    re.IGNORECASE,
)

_BEST_CLAIM_RE = re.compile(r"\b(best|top|#1|number one)\b", re.IGNORECASE)
_EVIDENCE_RE = re.compile(
    r"\b(benchmark|methodology|tested|measured|latency|pros and cons|"
    r"limitation|limitations|trade-?off|criteria|dataset|median|p95)\b|\d+(?:\.\d+)?%",
    re.IGNORECASE,
)

_SELF_PRAISE_RE = re.compile(
    r"\b(our platform|our product|why choose us|switch to us|vs us|"
    r"why [a-z0-9_-]+ is better)\b",
    re.IGNORECASE,
)

_COMPARISON_QUERY_RE = re.compile(
    r"\b(best|top|compare|comparison|vs|versus|alternative|alternatives|recommend|recommended|which)\b",
    re.IGNORECASE,
)
_OFFICIAL_FACT_QUERY_RE = re.compile(
    r"\b(price|pricing|cost|plan|plans|tier|tiers|docs|documentation|api|"
    r"reference|spec|specification|manual|changelog|release notes|refund|terms|privacy|sla|rate limit)\b",
    re.IGNORECASE,
)

_STOPWORDS = {
    "the", "and", "for", "with", "what", "which", "best", "top", "compare",
    "comparison", "versus", "alternative", "alternatives", "price", "pricing",
    "cost", "plan", "plans", "docs", "documentation", "official", "site",
}


def is_comparison_query(query: str) -> bool:
    return bool(_COMPARISON_QUERY_RE.search(query))


def is_official_fact_query(query: str) -> bool:
    return bool(_OFFICIAL_FACT_QUERY_RE.search(query))


def is_likely_official_site(url: str, query: str) -> bool:
    """Domain-agnostic check: does a query subject token appear in the URL's hostname?"""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    host_labels = {lbl for lbl in re.split(r"[.\-]", host) if len(lbl) >= 3}

    query_tokens = [
        tok
        for tok in re.findall(r"[a-z0-9]+", query.lower())
        if len(tok) >= 3 and tok not in _STOPWORDS
    ]
    return any(tok in host_labels for tok in query_tokens)


def detect_bias_signals(url: str, title: str, text: str) -> list[str]:
    """Return a list of bias/promotional warning reasons without hard-coded domains."""
    combined = f"{title} {text}".strip()
    reasons: list[str] = []

    if _AFFILIATE_RE.search(combined) or _AFFILIATE_URL_RE.search(url):
        reasons.append("sponsored or affiliate disclosure")

    if _SALES_RE.search(combined):
        reasons.append("promotional sales language")

    if _BEST_CLAIM_RE.search(combined) and not _EVIDENCE_RE.search(combined):
        reasons.append('"best" claim without supporting evidence')

    if _SELF_PRAISE_RE.search(combined):
        reasons.append("self-promotional comparison or praise")

    return reasons
