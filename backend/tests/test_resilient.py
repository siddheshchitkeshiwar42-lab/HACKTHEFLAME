"""Offline unit tests for Phase 1: resilient fetch, no-502 inspect, host demotion, SEC helper, search cache."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.adapters.sec import balance_sheet_url, filing_folder_url
from app.extraction import resilient
from app.extraction.resilient import BAD_HOST, fetch_first, is_bad_host, mark_bad_host
from app.main import app
from app.search import provider


def _handler(req: httpx.Request) -> httpx.Response:
    if req.url.host == "blocked.test":
        return httpx.Response(403)
    if req.url.host == "dead.test":
        raise httpx.ConnectError("x")
    return httpx.Response(200, text="ok")


def _run_fetch(urls: list[str]) -> list[tuple[str, str]]:
    async def go() -> list[tuple[str, str]]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as c:
            return await fetch_first(urls, client=c)

    return asyncio.run(go())


def test_blocked_and_dead_are_skipped() -> None:
    BAD_HOST.clear()
    resilient.CACHE.clear()
    out = _run_fetch(["https://blocked.test/a", "https://dead.test/b", "https://good.test/c"])
    assert out == [("https://good.test/c", "ok")]
    assert is_bad_host("https://blocked.test/anything")
    assert is_bad_host("https://dead.test/anything")
    assert not is_bad_host("https://good.test/anything")


def test_all_fail_returns_empty_not_exception() -> None:
    BAD_HOST.clear()
    resilient.CACHE.clear()
    assert _run_fetch(["https://dead.test/z"]) == []
    assert _run_fetch([]) == []


def test_balance_sheet_report_picked() -> None:
    xml = """<FilingSummary><MyReports>
    <Report><ShortName>Consolidated Balance Sheets (Parenthetical)</ShortName><HtmlFileName>R6.htm</HtmlFileName></Report>
    <Report><ShortName>Consolidated Statements of Financial Position</ShortName><HtmlFileName>R5.htm</HtmlFileName></Report>
    </MyReports></FilingSummary>"""
    assert balance_sheet_url(xml, "https://x/f/") == "https://x/f/R5.htm"


def test_filing_folder_url() -> None:
    url = "https://www.sec.gov/Archives/edgar/data/12927/000001292719000010/ba-20181231.htm"
    assert filing_folder_url(url) == "https://www.sec.gov/Archives/edgar/data/12927/000001292719000010"
    assert filing_folder_url("https://example.com/Archives/edgar/data/12927/000001292719000010/a.htm") is None


def test_inspect_never_returns_502_on_403_or_timeout(monkeypatch) -> None:
    BAD_HOST.clear()
    client = TestClient(app)

    def raise_403(url: str, **_kwargs):
        req = httpx.Request("GET", url)
        resp = httpx.Response(403, request=req)
        raise httpx.HTTPStatusError("Forbidden", request=req, response=resp)

    monkeypatch.setattr("app.api.inspect.inspect_page", raise_403)
    res = client.post("/inspect", json={"url": "https://blocked-site.example/page", "query": "test"})
    assert res.status_code == 200
    data = res.json()
    assert data["outline"] == []
    assert data["warnings"][0]["code"] == "login_required"
    assert is_bad_host("https://blocked-site.example/other")

    def raise_timeout(url: str, **_kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr("app.api.inspect.inspect_page", raise_timeout)
    res2 = client.post("/inspect", json={"url": "https://slow-site.example/page", "query": "test"})
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["outline"] == []
    assert data2["warnings"][0]["code"] == "other"
    assert is_bad_host("https://slow-site.example/other")


def test_provider_demotes_bad_and_blocked_hosts() -> None:
    BAD_HOST.clear()
    mark_bad_host("https://flaky.example/x", 120.0)
    hits = [
        provider.RawSearchHit("Blocked", "https://www.biography.com/foo", "", None, 0.70, ""),
        provider.RawSearchHit("Flaky", "https://flaky.example/bar", "", None, 0.75, ""),
        provider.RawSearchHit("Good", "https://en.wikipedia.org/wiki/Foo", "", None, 0.65, ""),
    ]
    ranked = provider._demote_bad_hits(hits)
    assert ranked[0].url == "https://en.wikipedia.org/wiki/Foo"
    assert ranked[-1].trust_score < ranked[0].trust_score


def test_search_cache_roundtrip(tmp_path: Path, monkeypatch) -> None:
    cache_file = tmp_path / "search_cache.json"
    monkeypatch.setenv("AGENTSEEK_SEARCH_CACHE", str(cache_file))
    key = provider._search_cache_key("tavily", "Boeing 2018 10-K", "finance", "year", 5)
    hits = [
        provider.RawSearchHit(
            title="Boeing 2018 10-K",
            url="https://www.sec.gov/Archives/edgar/data/12927/000001292719000010/ba-20181231.htm",
            snippet="Property, plant and equipment, net",
            published_date="2019-02-08",
            trust_score=0.95,
            why_it_fits="Matched sec.gov",
        )
    ]
    provider._save_cached_hits(key, hits)
    loaded = provider._load_cached_hits(key)
    assert loaded is not None
    assert loaded[0].url == hits[0].url
    assert loaded[0].trust_score == hits[0].trust_score

