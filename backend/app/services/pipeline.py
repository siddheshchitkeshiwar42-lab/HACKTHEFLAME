"""Shared pipeline service called by both FastAPI endpoints and the MCP server."""

from __future__ import annotations

import json
from typing import Any

from app.database.cache import get_latest_snapshot_by_url, get_snapshot, save_snapshot
from app.extraction.cleaner import clean_html
from app.extraction.fetcher import fetch_html, validate_public_url
from app.metrics.tokens import count_tokens
from app.models import (
    FindResponse,
    FindResultItem,
    InspectResponse,
    OpenResponse,
    OutlineItem,
    WarningItem,
)
from app.retrieval.ranker import rank_sections
from app.retrieval.selector import select_within_budget
from app.retrieval.splitter import split_markdown
from app.search.provider import search_web


def _to_warning_items(messages: list[str]) -> list[WarningItem]:
    items: list[WarningItem] = []
    for msg in messages:
        lower = msg.lower()
        if "login" in lower or "401" in lower or "403" in lower:
            code = "login_required"
        elif "not found" in lower or "404" in lower:
            code = "not_found"
        elif "truncat" in lower or "partial" in lower or "empty" in lower:
            code = "partial"
        else:
            code = "other"
        items.append(WarningItem(code=code, detail=msg[:300]))
    return items


def find_pages(
    query: str,
    role: str | None = "",
    freshness: str | dict[str, Any] | None = None,
    max_results: int = 10,
    source: dict[str, Any] | None = None,
    account: dict[str, Any] | None = None,
) -> FindResponse:
    """Search for ranked URLs and count response tokens."""
    provider, hits = search_web(
        query=query,
        role=role,
        freshness=freshness,
        max_results=max_results,
        source=source,
        account=account,
    )
    results = [
        FindResultItem(
            url=h.url,
            title=h.title,
            date=h.published_date,
            trust=h.trust_score,
            why=h.why_it_fits[:300],
            snippet=h.snippet,
            published_date=h.published_date,
            source_date=h.published_date,
            trust_score=h.trust_score,
            why_it_fits=h.why_it_fits,
        )
        for h in hits[:10]
    ]
    warnings: list[WarningItem] = []
    if not results:
        warnings.append(WarningItem(code="not_found", detail="Search provider returned 0 results for this query."))

    payload_text = json.dumps([r.model_dump() for r in results])
    return FindResponse(
        query=query,
        provider=provider,
        results=results,
        response_tokens=count_tokens(payload_text),
        warnings=warnings,
    )


def inspect_page(
    url: str,
    query: str = "",
    account: dict[str, Any] | None = None,
) -> InspectResponse:
    """Fetch, clean, split, rank, cache, and return a page outline without full body text."""
    fetched = fetch_html(url, account=account)
    cleaned = clean_html(
        html=fetched.html,
        final_url=fetched.final_url,
        url=fetched.url,
        warnings=fetched.warnings,
    )
    sections = split_markdown(cleaned.markdown)
    ranked = rank_sections(sections, query)[:200]

    snapshot_id = save_snapshot(
        url=cleaned.url,
        final_url=cleaned.final_url,
        title=cleaned.title,
        raw_tokens=cleaned.raw_tokens,
        clean_tokens=cleaned.clean_tokens,
        warnings=cleaned.warnings,
        sections=sections,
        query=query,
    )

    query_terms = {t for t in query.lower().split() if len(t) > 1}
    outline = []
    for item in ranked:
        sec = item.section
        body_lines = [
            ln.strip()
            for ln in sec.text.splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")
        ]
        summary = " ".join(body_lines)[:180]
        if query_terms and body_lines:
            best_line = max(
                body_lines,
                key=lambda ln: sum(1 for t in query_terms if t in ln.lower()),
            )
            if any(t in best_line.lower() for t in query_terms):
                summary = best_line[:200]
        outline.append(
            OutlineItem(
                slice_id=sec.slice_id,
                kind=sec.kind,
                title=sec.heading,
                tokens=sec.token_count,
                heading=sec.heading,
                heading_path=sec.heading_path,
                level=sec.level,
                score=item.score,
                relevance_score=item.score,
                summary=summary,
                token_count=sec.token_count,
            )
        )

    outline_payload = json.dumps([item.model_dump() for item in outline])
    response_tokens = count_tokens(outline_payload)

    return InspectResponse(
        url=cleaned.url,
        final_url=cleaned.final_url,
        title=cleaned.title,
        snapshot_id=snapshot_id,
        outline=outline,
        sections=outline,
        raw_tokens=cleaned.raw_tokens,
        clean_tokens=cleaned.clean_tokens,
        response_tokens=response_tokens,
        warnings=_to_warning_items(cleaned.warnings),
    )


def open_slice(
    url: str,
    slice_id: str,
    snapshot_id: str | None = None,
    query: str = "",
    max_tokens: int = 800,
    account: dict[str, Any] | None = None,
) -> OpenResponse:
    """Return a single section slice within max_tokens from cache (or re-fetch if needed)."""
    validate_public_url(url)
    raw_warnings: list[str] = []

    snapshot = get_snapshot(snapshot_id) if snapshot_id else None
    if snapshot is None:
        if snapshot_id:
            raw_warnings.append(f"Snapshot {snapshot_id!r} not found; falling back to cache/refetch.")
        snapshot = get_latest_snapshot_by_url(url)

    if snapshot is None:
        fetched = fetch_html(url, account=account)
        cleaned = clean_html(
            html=fetched.html,
            final_url=fetched.final_url,
            url=fetched.url,
            warnings=fetched.warnings,
        )
        sections = split_markdown(cleaned.markdown)
        new_id = save_snapshot(
            url=cleaned.url,
            final_url=cleaned.final_url,
            title=cleaned.title,
            raw_tokens=cleaned.raw_tokens,
            clean_tokens=cleaned.clean_tokens,
            warnings=cleaned.warnings,
            sections=sections,
            query=query,
        )
        snapshot = get_snapshot(new_id)
        assert snapshot is not None

    raw_warnings.extend(snapshot.warnings)

    target = next((s for s in snapshot.sections if s.slice_id == slice_id), None)
    if target is None:
        raise KeyError(f"slice_id {slice_id!r} not found in snapshot {snapshot.snapshot_id!r}")

    effective_query = query.strip() or snapshot.query
    selected = select_within_budget(target, max_tokens=max_tokens, query=effective_query)
    if selected.evidence_status != "complete":
        raw_warnings.append(
            f"Slice truncated to {selected.token_count}/{target.token_count} tokens ({selected.evidence_status})."
        )

    orig_tokens = snapshot.raw_tokens or snapshot.clean_tokens or selected.token_count
    reduction = round((1.0 - (selected.token_count / orig_tokens)) * 100.0, 2) if orig_tokens > 0 else 0.0

    return OpenResponse(
        url=snapshot.final_url,
        snapshot_id=snapshot.snapshot_id,
        slice_id=target.slice_id,
        kind=target.kind,
        content=selected.text,
        date=None,
        heading=target.heading,
        heading_path=target.heading_path,
        text=selected.text,
        token_count=selected.token_count,
        returned_tokens=selected.token_count,
        original_tokens=orig_tokens,
        token_reduction_percent=reduction,
        max_tokens=selected.max_tokens,
        evidence_status=selected.evidence_status,
        kept_conditions=selected.kept_conditions,
        warnings=_to_warning_items(raw_warnings),
    )
