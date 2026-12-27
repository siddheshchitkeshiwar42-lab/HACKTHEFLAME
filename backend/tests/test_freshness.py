"""Tests for freshness ranking, date extraction, deprecation warnings, and cache expiration."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.database.cache import save_snapshot
from app.extraction.dates import extract_source_date
from app.extraction.fetcher import FetchResult
from app.main import app
from app.retrieval.splitter import Section
from app.search.provider import RawSearchHit


def test_newer_page_beats_old_one_on_latest_query(monkeypatch) -> None:
    now_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    old_hit = RawSearchHit(
        title="Framework Release Notes",
        url="https://example.org/old-release",
        snippet="Framework release notes and migration steps.",
        published_date="2020-01-15",
        trust_score=0.75,
        why_it_fits="Matched example.org",
    )
    new_hit = RawSearchHit(
        title="Framework Release Notes",
        url="https://example.org/new-release",
        snippet="Framework release notes and migration steps.",
        published_date=now_date,
        trust_score=0.75,
        why_it_fits="Matched example.org",
    )
    monkeypatch.setattr(
        "app.services.pipeline.search_web",
        lambda query, role="", freshness=None, max_results=10, source=None, account=None: (
            "tavily",
            [old_hit, new_hit],
        ),
    )

    client = TestClient(app)
    res = client.post("/find", json={"query": "latest framework release notes", "max_results": 2}).json()
    assert res["results"][0]["url"] == new_hit.url
    assert res["results"][1]["url"] == old_hit.url


def test_irrelevant_new_page_does_not_win(monkeypatch) -> None:
    now_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    irrelevant_new = RawSearchHit(
        title="Weekend Gardening Tips",
        url="https://garden.example.org/tips",
        snippet="How to water tomatoes and prune roses in spring.",
        published_date=now_date,
        trust_score=0.80,
        why_it_fits="Matched garden.example.org",
    )
    relevant_older = RawSearchHit(
        title="Python Asyncio Queue Guide",
        url="https://docs.example.org/asyncio-queue",
        snippet="Using asyncio.Queue with worker tasks and backpressure.",
        published_date="2023-05-10",
        trust_score=0.80,
        why_it_fits="Matched docs.example.org",
    )
    monkeypatch.setattr(
        "app.services.pipeline.search_web",
        lambda query, role="", freshness=None, max_results=10, source=None, account=None: (
            "tavily",
            [irrelevant_new, relevant_older],
        ),
    )

    client = TestClient(app)
    res = client.post("/find", json={"query": "latest asyncio queue worker guide"}).json()
    assert res["results"][0]["url"] == relevant_older.url


def test_past_year_question_prefers_requested_year(monkeypatch) -> None:
    now_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    hit_2026 = RawSearchHit(
        title="Annual Report 2026",
        url="https://example.com/report-2026",
        snippet="Financial balance sheet for fiscal year 2026.",
        published_date=now_date,
        trust_score=0.80,
        why_it_fits="Matched example.com",
    )
    hit_2018 = RawSearchHit(
        title="Annual Report 2018",
        url="https://example.com/report-2018",
        snippet="Financial balance sheet for fiscal year 2018.",
        published_date="2019-02-14",
        trust_score=0.80,
        why_it_fits="Matched example.com",
    )
    monkeypatch.setattr(
        "app.services.pipeline.search_web",
        lambda query, role="", freshness=None, max_results=10, source=None, account=None: (
            "tavily",
            [hit_2026, hit_2018],
        ),
    )

    client = TestClient(app)
    res = client.post("/find", json={"query": "annual report 2018 balance sheet"}).json()
    assert res["results"][0]["url"] == hit_2018.url


def test_page_with_no_date_returns_null_source_date() -> None:
    html = "<html><head><title>Undated Page</title></head><body><p>Just facts.</p></body></html>"
    assert extract_source_date(html) is None


def test_expired_cache_entry_is_refetched_on_latest_query(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENTSEEK_DB_PATH", str(tmp_path / "cache_exp.db"))
    monkeypatch.setenv("AGENTSEEK_CACHE_MAX_AGE_SECONDS", "60")
    monkeypatch.setattr("app.services.pipeline.validate_public_url", lambda u: u)

    old_fetched = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    save_snapshot(
        url="https://example.com/changelog",
        final_url="https://example.com/changelog",
        title="Changelog",
        raw_tokens=50,
        clean_tokens=20,
        warnings=[],
        sections=[
            Section(
                slice_id="s0",
                heading="Changelog",
                heading_path=["Changelog"],
                level=1,
                text="# Changelog\n\nOld version 1.0 released.",
                token_count=10,
            )
        ],
        source_date="2024-01-01",
        fetched_at=old_fetched,
    )

    fresh_html = """<!DOCTYPE html><html><head>
    <title>Changelog</title>
    <meta property="article:published_time" content="2026-12-20T00:00:00Z" />
    </head><body><article><h1>Changelog</h1><p>New version 2.0 released with streaming support.</p></article></body></html>"""

    monkeypatch.setattr(
        "app.services.pipeline.fetch_html",
        lambda u, **_kwargs: FetchResult(
            url=u,
            final_url=u,
            html=fresh_html,
            status_code=200,
            content_type="text/html",
            warnings=[],
        ),
    )

    client = TestClient(app)
    ins = client.post("/inspect", json={"url": "https://example.com/changelog", "query": "latest changelog"}).json()
    assert "2.0" in ins["outline"][0]["summary"]
    opn = client.post(
        "/open",
        json={"url": "https://example.com/changelog", "slice_id": ins["outline"][0]["slice_id"], "snapshot_id": ins["snapshot_id"]},
    ).json()
    assert opn["date"] == "2026-12-20"
    assert "2.0" in opn["content"]


def test_failed_refetch_returns_cached_copy_with_outdated_warning(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENTSEEK_DB_PATH", str(tmp_path / "cache_fail.db"))
    monkeypatch.setenv("AGENTSEEK_CACHE_MAX_AGE_SECONDS", "60")
    monkeypatch.setattr("app.services.pipeline.validate_public_url", lambda u: u)

    old_fetched = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    save_snapshot(
        url="https://example.com/status",
        final_url="https://example.com/status",
        title="Status",
        raw_tokens=50,
        clean_tokens=20,
        warnings=[],
        sections=[
            Section(
                slice_id="s0",
                heading="Status",
                heading_path=["Status"],
                level=1,
                text="# Status\n\nCached service status from earlier.",
                token_count=10,
            )
        ],
        source_date="2025-06-01",
        fetched_at=old_fetched,
    )

    def fail_fetch(_url: str, **_kwargs):
        raise httpx.ConnectError("upstream unreachable")

    monkeypatch.setattr("app.services.pipeline.fetch_html", fail_fetch)

    client = TestClient(app)
    ins = client.post("/inspect", json={"url": "https://example.com/status", "query": "current status"}).json()
    assert len(ins["outline"]) == 1
    assert "Cached service status" in ins["outline"][0]["summary"]
    assert any(w["code"] == "outdated" and "may be outdated" in w["detail"] for w in ins["warnings"])


def test_undated_hits_use_snippet_year_for_recency_without_inventing_source_date(monkeypatch) -> None:
    old_hit = RawSearchHit(
        title="Policy Limits",
        url="https://example.org/policy-2019",
        snippet="Effective 2019-03-01, the limit was 50 units.",
        published_date=None,
        trust_score=0.75,
        why_it_fits="Matched example.org",
    )
    new_hit = RawSearchHit(
        title="Policy Limits",
        url="https://example.org/policy-2026",
        snippet="Effective 2026-12-01, the revised limit is 120 units.",
        published_date=None,
        trust_score=0.75,
        why_it_fits="Matched example.org",
    )
    monkeypatch.setattr(
        "app.services.pipeline.search_web",
        lambda query, role="", freshness=None, max_results=10, source=None, account=None: (
            "site",
            [old_hit, new_hit],
        ),
    )

    client = TestClient(app)
    res = client.post("/find", json={"query": "current policy limit after amendments"}).json()
    assert res["results"][0]["url"] == new_hit.url
    assert res["results"][0]["source_date"] is None
