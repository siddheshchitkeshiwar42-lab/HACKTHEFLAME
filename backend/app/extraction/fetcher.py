"""Safe HTTP/HTTPS page fetcher with SSRF, redirect, retry, size, and timeout guards."""

from __future__ import annotations

import ipaddress
import os
import socket
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import httpx

MAX_REDIRECTS = 5
MAX_RESPONSE_BYTES = 15 * 1024 * 1024  # 15 MB (handles large 10-K filings)
REQUEST_TIMEOUT_S = 20.0
USER_AGENT = os.getenv(
    "AGENTSEEK_USER_AGENT",
    "AgentSeek/1.0 (siddheshchitkeshiwar42@gmail.com)",
)


@dataclass
class FetchResult:
    url: str
    final_url: str
    html: str
    status_code: int
    content_type: str
    warnings: list[str] = field(default_factory=list)


def _is_blocked_ip(ip_str: str) -> bool:
    """Return True if the IP is private, loopback, link-local, reserved, or multicast."""
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(url: str) -> str:
    """Validate that a URL is HTTP/HTTPS and does not resolve to a private/local address."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r} (only http/https allowed)")
    if not parsed.hostname:
        raise ValueError("URL must include a hostname")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "localhost.localdomain"}:
        raise ValueError(f"Blocked local hostname: {hostname}")

    try:
        addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise ValueError(f"DNS resolution failed for {hostname}: {exc}") from exc

    if not addr_info:
        raise ValueError(f"No addresses resolved for {hostname}")

    for info in addr_info:
        ip_str = info[4][0]
        ip_clean = ip_str.split("%", 1)[0]
        if _is_blocked_ip(ip_clean):
            raise ValueError(f"Blocked non-public IP {ip_clean} for {hostname}")

    return url.strip()


def fetch_html(url: str, account: dict[str, str] | None = None) -> FetchResult:
    """Fetch HTML safely with redirect validation, retry, size limit, and timeout."""
    warnings: list[str] = []
    current_url = validate_public_url(url)
    origin_host = (urlparse(current_url).hostname or "").lower()

    base_headers = {
        "User-Agent": os.getenv("AGENTSEEK_USER_AGENT", USER_AGENT),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate",
    }

    with httpx.Client(
        timeout=REQUEST_TIMEOUT_S,
        follow_redirects=False,
        headers=base_headers,
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            req_headers: dict[str, str] = {}
            current_host = (urlparse(current_url).hostname or "").lower()
            if account and account.get("cookie") and current_host == origin_host:
                req_headers["Cookie"] = str(account["cookie"])

            last_exc: Exception | None = None
            for attempt in range(2):
                try:
                    with client.stream("GET", current_url, headers=req_headers) as response:
                        if response.status_code in {429, 503} and attempt == 0:
                            time.sleep(0.5)
                            continue
                        if response.is_redirect:
                            location = response.headers.get("location")
                            if not location:
                                raise ValueError("Redirect response missing Location header")
                            next_url = urljoin(current_url, location)
                            current_url = validate_public_url(next_url)
                            last_exc = None
                            break

                        if response.status_code in {401, 403}:
                            return FetchResult(
                                url=url,
                                final_url=current_url,
                                html="",
                                status_code=response.status_code,
                                content_type=response.headers.get("content-type", "").lower(),
                                warnings=[],
                            )

                        response.raise_for_status()

                        content_type = response.headers.get("content-type", "").lower()
                        if (
                            content_type
                            and "html" not in content_type
                            and "xml" not in content_type
                            and "text/plain" not in content_type
                        ):
                            warnings.append(f"Unexpected content-type: {content_type}")

                        content_length = response.headers.get("content-length")
                        if content_length and content_length.isdigit() and int(content_length) > MAX_RESPONSE_BYTES:
                            warnings.append(
                                f"Large response ({content_length} bytes); truncating at {MAX_RESPONSE_BYTES} bytes"
                            )

                        chunks: list[bytes] = []
                        total_bytes = 0
                        for chunk in response.iter_bytes():
                            total_bytes += len(chunk)
                            if total_bytes > MAX_RESPONSE_BYTES:
                                warnings.append(f"Response truncated at {MAX_RESPONSE_BYTES} bytes")
                                break
                            chunks.append(chunk)

                        encoding = response.encoding or "utf-8"
                        html = b"".join(chunks).decode(encoding, errors="replace")
                        return FetchResult(
                            url=url,
                            final_url=current_url,
                            html=html,
                            status_code=response.status_code,
                            content_type=content_type,
                            warnings=warnings,
                        )
                except httpx.TimeoutException as exc:
                    last_exc = exc
                    if attempt == 0:
                        time.sleep(0.3)
                        continue
                    raise
            if last_exc is not None:
                raise last_exc

    raise ValueError(f"Exceeded maximum redirects ({MAX_REDIRECTS})")
