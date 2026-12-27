"""Shared pipeline service called by both FastAPI endpoints and the MCP server."""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.adapters.sec import balance_sheet_url, filing_folder_url
from app.adapters.sec_xbrl import fetch_sec_balance_sheet_markdown, parse_sec_filing_url
from app.database.cache import (
    get_latest_snapshot_by_url,
    get_snapshot,
    is_snapshot_expired,
    save_snapshot,
)
from app.extraction.cleaner import clean_html
from app.extraction.fetcher import fetch_html, validate_public_url
from app.extraction.pdf_parser import fetch_and_extract_pdf_markdown, is_pdf_url
from app.extraction.sanitizer import sanitize_prompt_injection, strip_hidden_html
from app.metrics.tokens import count_tokens
from app.models import (
    FindResponse,
    FindResultItem,
    InspectResponse,
    OpenResponse,
    OutlineItem,
    WarningItem,
)
from app.retrieval.claim_slice import html_claim_slice
from app.retrieval.minimal_slice import html_prose_slice, prefers_table, table_slice
from app.retrieval.multihop import find_multihop_hits, is_multihop_query, slot_query_for_page
from app.retrieval.precise import best as precise_best, chunk_page as precise_chunk_page
from app.retrieval.table_pairs import table_pairs
from app.retrieval.version_select import release_index_slice
from app.retrieval.ranker import rank_sections
from app.retrieval.selector import select_within_budget
from app.retrieval.splitter import Section, split_markdown
from app.search.bias import detect_bias_signals, is_likely_official_site, is_official_fact_query
from app.search.provider import (
    apply_bias_adjustment,
    is_recency_query,
    rank_by_freshness_and_relevance,
    search_web,
)


def _to_warning_items(messages: list[str]) -> list[WarningItem]:
    items: list[WarningItem] = []
    for msg in messages:
        lower = msg.lower()
        if "injection" in lower:
            code = "injection"
        elif (
            "login" in lower
            or "401" in lower
            or "403" in lower
            or "paywall" in lower
        ):
            code = "login_required"
        elif "not found" in lower or "404" in lower:
            code = "not_found"
        elif (
            "outdated" in lower
            or "deprecated" in lower
            or "archived" in lower
            or "superseded" in lower
        ):
            code = "outdated"
        elif "truncat" in lower or "partial" in lower or "empty" in lower or "unreadable" in lower:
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
    hits, bias_warnings = apply_bias_adjustment(hits, query)
    hits, freshness_warnings = rank_by_freshness_and_relevance(
        hits, query=query, freshness=freshness, max_results=min(max_results, 10), role=role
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
        for h in hits
    ]
    if not source and not account and is_multihop_query(query):
        try:
            mh_hits = find_multihop_hits(query, max_slots=3)
        except Exception:
            mh_hits = []
        if mh_hits:
            mh_items = [
                FindResultItem(
                    url=m.url,
                    title=m.title,
                    date=None,
                    trust=0.95,
                    why=m.why[:300],
                    snippet=m.snippet,
                    published_date=None,
                    source_date=None,
                    trust_score=0.95,
                    why_it_fits=m.why[:300],
                )
                for m in mh_hits
            ]
            seen_urls = {item.url for item in mh_items}
            results = [*mh_items, *[r for r in results if r.url not in seen_urls]][:10]
    warnings: list[WarningItem] = _to_warning_items(bias_warnings + freshness_warnings)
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
    validate_public_url(url)

    # For SEC EDGAR filing archive URLs, fetch exact XBRL balance sheet facts directly
    if parse_sec_filing_url(url) is not None:
        xbrl_md = fetch_sec_balance_sheet_markdown(url)
        if not xbrl_md:
            folder = filing_folder_url(url)
            if folder:
                try:
                    summary_fetch = fetch_html(folder + "/FilingSummary.xml", account=account)
                    bs_url = balance_sheet_url(summary_fetch.html, folder)
                    if bs_url:
                        url = bs_url
                except Exception:
                    pass
        if xbrl_md:
            sections = split_markdown(xbrl_md)
            ranked = rank_sections(sections, query)[:12]
            raw_tok = count_tokens(xbrl_md)
            snapshot_id = save_snapshot(
                url=url,
                final_url=url,
                title=sections[0].heading if sections else url,
                raw_tokens=raw_tok,
                clean_tokens=raw_tok,
                warnings=[],
                sections=sections,
                query=query,
            )
            outline = _build_outline(ranked)
            resp_tok = count_tokens(json.dumps([i.model_dump() for i in outline]))
            return InspectResponse(
                url=url,
                final_url=url,
                title=sections[0].heading if sections else url,
                snapshot_id=snapshot_id,
                outline=outline,
                sections=outline,
                raw_tokens=raw_tok,
                clean_tokens=raw_tok,
                response_tokens=resp_tok,
                warnings=[],
            )

    if is_pdf_url(url):
        pdf_md, pdf_warns = fetch_and_extract_pdf_markdown(url)
        sections = split_markdown(pdf_md)
        ranked = rank_sections(sections, query)[:8]
        tok_count = count_tokens(pdf_md)
        snapshot_id = save_snapshot(
            url=url,
            final_url=url,
            title=url.rsplit("/", 1)[-1],
            raw_tokens=tok_count,
            clean_tokens=tok_count,
            warnings=pdf_warns,
            sections=sections,
            query=query,
        )
        outline = _build_outline(ranked)
        resp_tok = count_tokens(json.dumps([i.model_dump() for i in outline]))
        return InspectResponse(
            url=url,
            final_url=url,
            title=url.rsplit("/", 1)[-1],
            snapshot_id=snapshot_id,
            outline=outline,
            sections=outline,
            raw_tokens=tok_count,
            clean_tokens=tok_count,
            response_tokens=resp_tok,
            warnings=_to_warning_items(pdf_warns),
        )

    cached = get_latest_snapshot_by_url(url)
    want_fresh = is_recency_query(query, None)

    if cached is not None and want_fresh and not is_snapshot_expired(cached):
        ranked = rank_sections(cached.sections, query)[:200]
        outline = _build_outline(ranked)
        return InspectResponse(
            url=cached.url,
            final_url=cached.final_url,
            title=cached.title,
            snapshot_id=cached.snapshot_id,
            outline=outline,
            sections=outline,
            raw_tokens=cached.raw_tokens,
            clean_tokens=cached.clean_tokens,
            response_tokens=count_tokens(json.dumps([i.model_dump() for i in outline])),
            warnings=_to_warning_items(cached.warnings),
        )

    try:
        fetched = fetch_html(url, account=account)
    except (httpx.HTTPError, ValueError) as exc:
        if cached is not None:
            ranked = rank_sections(cached.sections, query)[:200]
            outline = _build_outline(ranked)
            warn_list = list(cached.warnings) + [f"may be outdated: refetch failed ({exc})"]
            return InspectResponse(
                url=cached.url,
                final_url=cached.final_url,
                title=cached.title,
                snapshot_id=cached.snapshot_id,
                outline=outline,
                sections=outline,
                raw_tokens=cached.raw_tokens,
                clean_tokens=cached.clean_tokens,
                response_tokens=count_tokens(json.dumps([i.model_dump() for i in outline])),
                warnings=_to_warning_items(warn_list),
            )
        raise
    cleaned = clean_html(
        html=fetched.html,
        final_url=fetched.final_url,
        url=fetched.url,
        warnings=fetched.warnings,
        status_code=fetched.status_code,
    )
    if cleaned.markdown and not (is_official_fact_query(query) and is_likely_official_site(cleaned.final_url, query)):
        bias_reasons = detect_bias_signals(cleaned.final_url, cleaned.title or "", cleaned.markdown[:4000])
        if bias_reasons:
            cleaned.warnings.append(f"possibly biased source: {'; '.join(bias_reasons)}")
    sections = split_markdown(cleaned.markdown)
    effective_query = slot_query_for_page(query, cleaned.title, cleaned.final_url or url)
    minimal_section: Section | None = None
    if effective_query.strip():
        minimal_text: str | None = None
        minimal_kind = "section"
        url_lower = (cleaned.final_url or url).lower()
        is_court_opinion = any(
            h in url_lower for h in ("law.cornell.edu/supremecourt", "courtlistener.com/opinion", "justia.com/cases", "supremecourt.gov")
        )
        is_pep = "peps.python.org/pep-" in url_lower
        is_release_index = any(
            k in url_lower
            for k in (
                "sqlite.org/chronology",
                "go.dev/doc/devel/release",
                "ruby-lang.org/en/downloads/releases",
                "djangoproject.com/en/",
            )
        )

        if is_release_index:
            minimal_text = release_index_slice(fetched.html, effective_query)
            minimal_kind = "table" if minimal_text else "section"
        elif is_court_opinion:
            opinion_html = fetched.html
            # Cornell LII landing pages link the full opinion at .../USSC_PRO_...
            if "law.cornell.edu/supremecourt/text/" in url_lower and "ussc_pro_" not in url_lower:
                from bs4 import BeautifulSoup
                from urllib.parse import urljoin

                csoup = BeautifulSoup(fetched.html, "html.parser")
                op_links = []
                for a in csoup.find_all("a", href=True):
                    href = str(a["href"])
                    if "/supremecourt/text/" in href and "ussc_pro_" in href.lower():
                        full_href = urljoin(cleaned.final_url, href)
                        if full_href not in op_links:
                            op_links.append(full_href)
                # Prefer the first opinion subpage (majority opinion)
                if op_links:
                    try:
                        op_fetch = fetch_html(op_links[0], account=account)
                        if len(op_fetch.html) > len(opinion_html):
                            opinion_html = op_fetch.html
                    except Exception:
                        pass
            minimal_text = html_claim_slice(opinion_html, effective_query, top=4, opinion=True)
            minimal_kind = "section"
        elif is_pep and prefers_table(effective_query):
            minimal_text = table_slice(fetched.html, effective_query)
            if minimal_text:
                minimal_kind = "table"
            else:
                minimal_text = html_claim_slice(fetched.html, effective_query, top=4, opinion=False)
        elif is_pep:
            minimal_text = html_claim_slice(fetched.html, effective_query, top=4, opinion=False)
            minimal_kind = "section"
        elif prefers_table(effective_query):
            minimal_text = table_slice(fetched.html, effective_query) or table_pairs(fetched.html, effective_query)
            if minimal_text:
                minimal_kind = "table"
        if not minimal_text:
            minimal_text = html_prose_slice(fetched.html, effective_query)
            minimal_kind = "section"
        if not minimal_text and not prefers_table(effective_query):
            minimal_text = table_slice(fetched.html, effective_query) or table_pairs(fetched.html, effective_query)
            if minimal_text:
                minimal_kind = "table"
        if not minimal_text:
            p_res = precise_best(
                effective_query,
                precise_chunk_page(fetched.html, cleaned.final_url, cleaned.title or ""),
                max_tokens=300,
                top=3,
            )
            if p_res["evidence_status"] == "sufficient":
                minimal_text = p_res["evidence"]
                minimal_kind = "section"
        if minimal_text:
            minimal_text, m_inj_warns = sanitize_prompt_injection(
                minimal_text, page_context=cleaned.title or ""
            )
            for w in m_inj_warns:
                if w not in cleaned.warnings:
                    cleaned.warnings.append(w)
            first_line = minimal_text.splitlines()[0].strip()[:80] or "Minimal evidence"
            minimal_section = Section(
                slice_id="m0",
                heading=first_line,
                heading_path=[first_line],
                level=2,
                text=minimal_text,
                token_count=count_tokens(minimal_text),
                kind=minimal_kind,
            )

    ranked = rank_sections(sections, effective_query)[: (7 if minimal_section else 8)]
    if minimal_section is not None and minimal_section.kind == "section" and ranked:
        minimal_section.heading = ranked[0].section.heading
        minimal_section.heading_path = ranked[0].section.heading_path
        minimal_section.level = ranked[0].section.level
    cached_sections = ([minimal_section, *sections]) if minimal_section else sections

    snapshot_id = save_snapshot(
        url=cleaned.url,
        final_url=cleaned.final_url,
        title=cleaned.title,
        raw_tokens=cleaned.raw_tokens,
        clean_tokens=cleaned.clean_tokens,
        warnings=cleaned.warnings,
        sections=cached_sections,
        source_date=cleaned.source_date,
        query=effective_query,
    )

    outline = _build_outline(ranked, minimal_section=minimal_section, query=effective_query)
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


def _build_outline(
    ranked,
    minimal_section: Section | None = None,
    query: str = "",
) -> list[OutlineItem]:
    query_terms = {t for t in query.lower().split() if len(t) > 1}
    outline = []
    if minimal_section is not None:
        m_lines = [ln.strip() for ln in minimal_section.text.splitlines() if ln.strip()]
        outline.append(
            OutlineItem(
                slice_id=minimal_section.slice_id,
                kind=minimal_section.kind,
                title=minimal_section.heading,
                tokens=minimal_section.token_count,
                heading=minimal_section.heading,
                heading_path=minimal_section.heading_path,
                level=minimal_section.level,
                score=999.0,
                relevance_score=999.0,
                summary=" ".join(m_lines)[:180],
                token_count=minimal_section.token_count,
            )
        )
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
    return outline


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
        if snapshot is not None and is_recency_query(query, None) and is_snapshot_expired(snapshot):
            try:
                fetched = fetch_html(url, account=account)
                cleaned = clean_html(
                    html=fetched.html,
                    final_url=fetched.final_url,
                    url=fetched.url,
                    warnings=fetched.warnings,
                    status_code=fetched.status_code,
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
                    source_date=cleaned.source_date,
                )
                snapshot = get_snapshot(new_id)
            except (httpx.HTTPError, ValueError) as exc:
                raw_warnings.append(f"may be outdated: refetch failed ({exc})")

    if snapshot is None:
        fetched = fetch_html(url, account=account)
        cleaned = clean_html(
            html=fetched.html,
            final_url=fetched.final_url,
            url=fetched.url,
            warnings=fetched.warnings,
            status_code=fetched.status_code,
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
            source_date=cleaned.source_date,
        )
        snapshot = get_snapshot(new_id)
        assert snapshot is not None

    raw_warnings.extend(snapshot.warnings)

    target = next((s for s in snapshot.sections if s.slice_id == slice_id), None)
    if target is None:
        raise KeyError(f"slice_id {slice_id!r} not found in snapshot {snapshot.snapshot_id!r}")

    if target.slice_id == "m0":
        selected_text = target.text
        selected_tokens = target.token_count
        orig_tokens = snapshot.raw_tokens or snapshot.clean_tokens or selected_tokens
        reduction = round((1.0 - (selected_tokens / orig_tokens)) * 100.0, 2) if orig_tokens > 0 else 0.0
        return OpenResponse(
            url=snapshot.final_url,
            snapshot_id=snapshot.snapshot_id,
            slice_id=target.slice_id,
            kind=target.kind,
            content=selected_text,
            date=snapshot.source_date,
            heading=target.heading,
            heading_path=target.heading_path,
            text=selected_text,
            token_count=selected_tokens,
            returned_tokens=selected_tokens,
            original_tokens=orig_tokens,
            token_reduction_percent=reduction,
            max_tokens=max_tokens,
            evidence_status="complete",
            kept_conditions=0,
            warnings=_to_warning_items(raw_warnings),
        )

    effective_query = query.strip() or snapshot.query
    effective_budget = max_tokens
    if target.kind == "table" and target.token_count > 600 and effective_query:
        effective_budget = min(max_tokens, 450)
    selected = select_within_budget(target, max_tokens=effective_budget, query=effective_query)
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
        date=snapshot.source_date,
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
