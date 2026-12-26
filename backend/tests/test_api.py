"""Tests for SQLite snapshot cache, pipeline service, and FastAPI inspect/open endpoints."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.extraction.fetcher import FetchResult
from app.main import app

SAMPLE_HTML = """<!DOCTYPE html>
<html>
<head><title>AgentSeek Sample Docs</title></head>
<body>
  <article>
    <h1>AgentSeek Guide</h1>
    <p>Overview of AgentSeek retrieval.</p>
    <h2>Authentication</h2>
    <p>Pass your API key in the X-API-Key header.</p>
    <p>Important: Never commit your API key to git.</p>
    <h2>Rate Limits</h2>
    <p>Free tier allows 60 requests per minute.</p>
  </article>
</body>
</html>
"""


def test_inspect_and_open_roundtrip(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "test_cache.db"
    monkeypatch.setenv("AGENTSEEK_DB_PATH", str(db_file))

    def fake_fetch(url: str, **_kwargs) -> FetchResult:
        return FetchResult(
            url=url,
            final_url=url,
            html=SAMPLE_HTML,
            status_code=200,
            content_type="text/html",
            warnings=[],
        )

    monkeypatch.setattr("app.services.pipeline.fetch_html", fake_fetch)
    monkeypatch.setattr("app.services.pipeline.validate_public_url", lambda u: u)

    client = TestClient(app)
    inspect_res = client.post(
        "/inspect",
        json={"url": "https://example.com/docs", "query": "API key header"},
    )
    assert inspect_res.status_code == 200
    data = inspect_res.json()
    assert data["snapshot_id"]
    assert data["response_tokens"] > 0
    assert data["outline"][0]["heading"] == "Authentication"

    slice_id = data["outline"][0]["slice_id"]
    snapshot_id = data["snapshot_id"]

    # Ensure open() reads from SQLite cache without re-fetching
    def fail_if_called(_url: str) -> FetchResult:
        raise AssertionError("fetch_html should not be called when snapshot is cached")

    monkeypatch.setattr("app.services.pipeline.fetch_html", fail_if_called)

    open_res = client.post(
        "/open",
        json={
            "url": "https://example.com/docs",
            "slice_id": slice_id,
            "snapshot_id": snapshot_id,
            "query": "API key",
            "max_tokens": 200,
        },
    )
    assert open_res.status_code == 200
    opened = open_res.json()
    assert opened["slice_id"] == slice_id
    assert opened["evidence_status"] == "complete"
    assert "X-API-Key" in opened["text"]
    assert opened["token_count"] <= 200


def test_inspect_blocks_private_ip(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENTSEEK_DB_PATH", str(tmp_path / "test_cache.db"))
    client = TestClient(app)
    res = client.post(
        "/inspect",
        json={"url": "http://127.0.0.1:8000/secret", "query": "secret"},
    )
    assert res.status_code == 400


def test_health_endpoint() -> None:
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_api_prefix_routes_match_frontend_contract(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENTSEEK_DB_PATH", str(tmp_path / "frontend_contract.db"))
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

    client = TestClient(app)
    ins = client.post("/api/inspect", json={"url": "https://example.com/docs", "query": "API key"})
    assert ins.status_code == 200
    ins_data = ins.json()
    assert ins_data["sections"][0]["relevance_score"] == ins_data["outline"][0]["score"]
    assert "summary" in ins_data["sections"][0]

    opn = client.post(
        "/api/open",
        json={
            "url": "https://example.com/docs",
            "slice_id": ins_data["sections"][0]["slice_id"],
            "snapshot_id": ins_data["snapshot_id"],
            "query": "API key",
            "max_tokens": 200,
        },
    )
    assert opn.status_code == 200
    opn_data = opn.json()
    assert opn_data["content"] == opn_data["text"]
    assert opn_data["heading"] == "Authentication"
    assert opn_data["returned_tokens"] == opn_data["token_count"]
    assert opn_data["original_tokens"] > 0
