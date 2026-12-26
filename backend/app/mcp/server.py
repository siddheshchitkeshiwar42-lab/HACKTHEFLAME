"""MCP Server (SDK v2 MCPServer) exposing find, inspect, and open via services/pipeline.py."""

from __future__ import annotations

from typing import Any

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer

from app.services.pipeline import find_pages, inspect_page, open_slice

load_dotenv()

mcp = MCPServer(
    "AgentSeek",
    instructions=(
        "Search and read only the parts of web pages needed to answer accurately. "
        "Workflow: find(query, role, freshness) -> inspect(url, query) -> open(url, slice_id, snapshot_id, query, max_tokens)."
    ),
)


@mcp.tool()
def find(
    query: str,
    role: str = "",
    freshness: str = "any",
    max_results: int = 5,
) -> dict[str, Any]:
    """Find ranked URLs with published date, trust score, and why each fits."""
    return find_pages(
        query=query,
        role=role,
        freshness=freshness,
        max_results=max_results,
    ).model_dump()


@mcp.tool()
def inspect(url: str, query: str) -> dict[str, Any]:
    """Return a page's ranked section outline, snapshot_id, and warnings without full body text."""
    return inspect_page(url=url, query=query).model_dump()


@mcp.tool()
def open(
    url: str,
    slice_id: str,
    snapshot_id: str | None = None,
    query: str = "",
    max_tokens: int = 800,
) -> dict[str, Any]:
    """Return only the requested section slice within max_tokens, preserving conditions."""
    return open_slice(
        url=url,
        slice_id=slice_id,
        snapshot_id=snapshot_id,
        query=query,
        max_tokens=max_tokens,
    ).model_dump()


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
