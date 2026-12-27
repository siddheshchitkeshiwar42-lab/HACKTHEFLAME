"""Tests for locked-page detection (401, 403, 200 login page, and normal short page)."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.extraction.fetcher import FetchResult
from app.main import app


def _mock_inspect(tmp_path: Path, monkeypatch, url: str, status_code: int, html: str, final_url: str | None = None):
    monkeypatch.setenv("AGENTSEEK_DB_PATH", str(tmp_path / "locked_test.db"))
    monkeypatch.setattr("app.services.pipeline.validate_public_url", lambda u: u)
    monkeypatch.setattr(
        "app.services.pipeline.fetch_html",
        lambda u, **_kwargs: FetchResult(
            url=u,
            final_url=final_url or u,
            html=html,
            status_code=status_code,
            content_type="text/html",
            warnings=[],
        ),
    )
    client = TestClient(app)
    return client.post("/inspect", json={"url": url, "query": "account details"})


def test_401_returns_locked_warning_and_no_evidence(tmp_path: Path, monkeypatch) -> None:
    res = _mock_inspect(tmp_path, monkeypatch, "https://example.com/private", 401, "")
    assert res.status_code == 200
    data = res.json()
    assert data["outline"] == []
    assert any(
        w["code"] == "login_required" and "page is locked or unreadable" in w["detail"] and "401" in w["detail"]
        for w in data["warnings"]
    )


def test_403_returns_locked_warning_and_no_evidence(tmp_path: Path, monkeypatch) -> None:
    res = _mock_inspect(tmp_path, monkeypatch, "https://example.com/forbidden", 403, "")
    assert res.status_code == 200
    data = res.json()
    assert data["outline"] == []
    assert any(
        w["code"] == "login_required" and "page is locked or unreadable" in w["detail"] and "403" in w["detail"]
        for w in data["warnings"]
    )


def test_200_login_page_is_detected_and_not_returned_as_evidence(tmp_path: Path, monkeypatch) -> None:
    login_html = """<!DOCTYPE html>
    <html>
      <head><title>Sign In</title></head>
      <body>
        <main>
          <h1>Sign in to continue</h1>
          <form action="/login" method="post">
            <input type="text" name="username" />
            <input type="password" name="password" />
            <button type="submit">Log in</button>
          </form>
        </main>
      </body>
    </html>
    """
    res = _mock_inspect(
        tmp_path,
        monkeypatch,
        "https://example.com/dashboard",
        200,
        login_html,
        final_url="https://example.com/login",
    )
    assert res.status_code == 200
    data = res.json()
    assert data["outline"] == []
    assert any(
        w["code"] == "login_required" and "page is locked or unreadable" in w["detail"]
        for w in data["warnings"]
    )


def test_normal_short_page_is_not_marked_locked(tmp_path: Path, monkeypatch) -> None:
    short_html = """<!DOCTYPE html>
    <html>
      <head><title>Service Status</title></head>
      <body>
        <article>
          <h1>Service Status</h1>
          <p>All API endpoints are operational. Scheduled maintenance occurs Sundays at 02:00 UTC.</p>
        </article>
      </body>
    </html>
    """
    res = _mock_inspect(tmp_path, monkeypatch, "https://example.com/status", 200, short_html)
    assert res.status_code == 200
    data = res.json()
    assert len(data["outline"]) >= 1
    assert not any("page is locked or unreadable" in w["detail"] for w in data["warnings"])
