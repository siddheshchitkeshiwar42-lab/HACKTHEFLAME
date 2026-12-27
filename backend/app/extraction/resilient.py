"""Never let one blocked or slow site turn into a 502."""

from __future__ import annotations

import asyncio
import os
import time
from urllib.parse import urlparse

import httpx

UA = os.getenv("AGENTSEEK_USER_AGENT", "AgentSeek/0.1 admin@agentseek.example")
CACHE: dict[str, str] = {}
BAD_HOST: dict[str, float] = {}  # host -> monotonic time it may be tried again


def host(url: str) -> str:
    """Return the normalized lowercase hostname for a URL (or bare host string)."""
    parsed = urlparse(url)
    return (parsed.hostname or url.split("/", 1)[0]).lower()


def is_bad_host(url_or_host: str) -> bool:
    """Return True if the host is currently in failure cooldown."""
    h = host(url_or_host)
    if not h:
        return False
    until = BAD_HOST.get(h, 0.0)
    if until > time.monotonic():
        return True
    if h in BAD_HOST:
        BAD_HOST.pop(h, None)
    return False


def mark_bad_host(url_or_host: str, ttl_s: float = 120.0) -> None:
    """Put a host on temporary cooldown after a block, timeout, or transport failure."""
    h = host(url_or_host)
    if not h:
        return
    new_until = time.monotonic() + max(1.0, float(ttl_s))
    if new_until > BAD_HOST.get(h, 0.0):
        BAD_HOST[h] = new_until


async def fetch_one(
    client: httpx.AsyncClient,
    url: str,
    timeout: float = 7.0,
    use_cache: bool = True,
) -> str | None:
    """Fetch a single URL without raising; records blocked/dead hosts in BAD_HOST."""
    if use_cache and url in CACHE:
        return CACHE[url]
    h = host(url)
    if is_bad_host(h):
        return None
    try:
        r = await asyncio.wait_for(client.get(url), timeout)
    except (httpx.HTTPError, asyncio.TimeoutError):
        mark_bad_host(h, 120.0)
        return None
    if r.status_code in (401, 403, 429):
        # The site says no: use another source instead of bypassing.
        mark_bad_host(h, 600.0)
        return None
    if r.status_code != 200 or not r.text.strip():
        return None
    if use_cache:
        CACHE[url] = r.text
    return r.text


async def fetch_first(
    urls: list[str],
    client: httpx.AsyncClient | None = None,
    deadline: float = 14.0,
    width: int = 3,
    use_cache: bool = True,
) -> list[tuple[str, str]]:
    """Fetch up to `width` URLs in parallel; return [(url, text)] that loaded in time, same order."""
    if not urls:
        return []
    own = client is None
    client = client or httpx.AsyncClient(
        headers={"User-Agent": os.getenv("AGENTSEEK_USER_AGENT", UA)},
        follow_redirects=True,
    )
    selected = list(urls[:width])
    tasks = [
        asyncio.create_task(fetch_one(client, u, use_cache=use_cache))
        for u in selected
    ]
    try:
        done, pending = await asyncio.wait(tasks, timeout=deadline)
        for t in pending:
            t.cancel()
        out: list[tuple[str, str]] = []
        for u, t in zip(selected, tasks):
            if t in done and not t.cancelled():
                res = t.result()
                if res:
                    out.append((u, res))
        return out
    finally:
        if own:
            await client.aclose()

