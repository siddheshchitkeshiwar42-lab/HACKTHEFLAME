"""Safety tests for SSRF redirect blocking, redirect limits, and response size caps."""

import httpx
import pytest

from app.extraction.fetcher import MAX_REDIRECTS, MAX_RESPONSE_BYTES, fetch_html


def _mock_client_factory(handler):
    transport = httpx.MockTransport(handler)

    class _PatchedClient(httpx.Client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    return _PatchedClient


def test_redirect_to_private_ip_is_blocked(monkeypatch) -> None:
    monkeypatch.setattr("app.extraction.fetcher.validate_public_url", _real_or_allow_example := (
        lambda url: (_ for _ in ()).throw(ValueError("Blocked non-public IP"))
        if "127.0.0.1" in url or "169.254.169.254" in url
        else url
    ))

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"})

    monkeypatch.setattr("app.extraction.fetcher.httpx.Client", _mock_client_factory(handler))

    with pytest.raises(ValueError, match="Blocked non-public IP"):
        fetch_html("https://example.com/start")


def test_excessive_redirects_raise_value_error(monkeypatch) -> None:
    monkeypatch.setattr("app.extraction.fetcher.validate_public_url", lambda url: url)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://example.com/loop"})

    monkeypatch.setattr("app.extraction.fetcher.httpx.Client", _mock_client_factory(handler))

    with pytest.raises(ValueError, match=f"Exceeded maximum redirects \\({MAX_REDIRECTS}\\)"):
        fetch_html("https://example.com/loop")


def test_oversized_content_length_raises_value_error(monkeypatch) -> None:
    monkeypatch.setattr("app.extraction.fetcher.validate_public_url", lambda url: url)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html", "content-length": str(MAX_RESPONSE_BYTES + 100)},
            text="ok",
        )

    monkeypatch.setattr("app.extraction.fetcher.httpx.Client", _mock_client_factory(handler))

    with pytest.raises(ValueError, match="Response too large"):
        fetch_html("https://example.com/huge")
