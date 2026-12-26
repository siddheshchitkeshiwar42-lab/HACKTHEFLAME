"""Tests for the MCP SDK v2 server tools (find, inspect, open)."""

import asyncio
import json
from pathlib import Path

from app.extraction.fetcher import FetchResult
from app.mcp.server import mcp
from app.search.provider import RawSearchHit

SAMPLE_HTML = """<!DOCTYPE html>
<html>
<head><title>MCP Test Page</title></head>
<body>
  <article>
    <h1>MCP Guide</h1>
    <p>General intro.</p>
    <h2>Configuration</h2>
    <p>Set MCP_PORT=8080 before starting.</p>
    <p>Warning: Must not bind to 0.0.0.0 in local dev.</p>
  </article>
</body>
</html>
"""


def test_mcp_lists_three_tools() -> None:
    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    assert names == {"find", "inspect", "open"}


def test_mcp_find_inspect_open_roundtrip(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENTSEEK_DB_PATH", str(tmp_path / "mcp_cache.db"))

    monkeypatch.setattr(
        "app.services.pipeline.search_web",
        lambda query, role="", freshness=None, max_results=10, source=None, account=None: (
            "tavily",
            [
                RawSearchHit(
                    title="MCP Test Page",
                    url="https://example.com/mcp",
                    snippet="Configuration details for MCP.",
                    published_date="2026-02-01",
                    trust_score=0.9,
                    why_it_fits="Matched example.com",
                )
            ],
        ),
    )
    monkeypatch.setattr(
        "app.services.pipeline.fetch_html",
        lambda url, **_kwargs: FetchResult(
            url=url,
            final_url=url,
            html=SAMPLE_HTML,
            status_code=200,
            content_type="text/html",
            warnings=[],
        ),
    )
    monkeypatch.setattr("app.services.pipeline.validate_public_url", lambda u: u)

    def _extract(result) -> dict:
        if getattr(result, "structuredContent", None) is not None:
            return result.structuredContent
        return json.loads(result.content[0].text)

    async def _run() -> None:
        find_data = _extract(await mcp.call_tool("find", {"query": "MCP config", "role": "developer"}))
        assert find_data["results"][0]["url"] == "https://example.com/mcp"

        inspect_data = _extract(
            await mcp.call_tool(
                "inspect",
                {"url": "https://example.com/mcp", "query": "Configuration"},
            )
        )
        slice_id = inspect_data["outline"][0]["slice_id"]
        snapshot_id = inspect_data["snapshot_id"]
        assert inspect_data["outline"][0]["heading"] == "Configuration"

        open_data = _extract(
            await mcp.call_tool(
                "open",
                {
                    "url": "https://example.com/mcp",
                    "slice_id": slice_id,
                    "snapshot_id": snapshot_id,
                    "query": "MCP_PORT",
                    "max_tokens": 200,
                },
            )
        )
        assert open_data["evidence_status"] == "complete"
        assert "8080" in open_data["text"]
        assert "Must not bind to 0.0.0.0" in open_data["text"]

    asyncio.run(_run())
