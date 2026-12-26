"""Tests for search provider and /find endpoint."""

from fastapi.testclient import TestClient

from app.main import app
from app.search.provider import RawSearchHit


def test_find_returns_ranked_results_and_token_count(monkeypatch) -> None:
    def fake_search_web(
        query: str,
        role: str | None = "",
        freshness=None,
        max_results: int = 10,
        source=None,
        account=None,
    ) -> tuple[str, list[RawSearchHit]]:
        return (
            "tavily",
            [
                RawSearchHit(
                    title="venv — Creation of virtual environments",
                    url="https://docs.python.org/3/library/venv.html",
                    snippet="The venv module supports creating lightweight virtual environments.",
                    published_date="2026-01-10",
                    trust_score=0.92,
                    why_it_fits="Matched docs.python.org for developer (published 2026-01-10)",
                )
            ],
        )

    monkeypatch.setattr("app.services.pipeline.search_web", fake_search_web)

    client = TestClient(app)
    res = client.post(
        "/find",
        json={"query": "python venv", "role": "developer", "freshness": "month", "max_results": 3},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["provider"] == "tavily"
    assert data["response_tokens"] > 0
    assert len(data["results"]) == 1
    assert data["results"][0]["trust_score"] == 0.92


def test_find_returns_503_when_no_api_key_configured(monkeypatch) -> None:
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.setenv("SEARCH_PROVIDER", "auto")

    client = TestClient(app)
    res = client.post("/find", json={"query": "python venv"})
    assert res.status_code == 503
