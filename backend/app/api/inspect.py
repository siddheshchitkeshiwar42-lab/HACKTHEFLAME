"""FastAPI router for /inspect."""

from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, HTTPException

from app.extraction.resilient import mark_bad_host
from app.models import InspectRequest, InspectResponse, WarningItem
from app.services.pipeline import inspect_page

logger = logging.getLogger("agentseek.inspect")
router = APIRouter(tags=["inspect"])


def _failed_inspect_response(url: str, code: str, detail: str) -> InspectResponse:
    """Return a valid agent-search/1 InspectResponse instead of a 502 on upstream failure."""
    return InspectResponse(
        url=url,
        final_url=url,
        title=None,
        snapshot_id="",
        outline=[],
        sections=[],
        raw_tokens=0,
        clean_tokens=0,
        response_tokens=0,
        warnings=[WarningItem(code=code, detail=detail[:300])],
    )


@router.post("/inspect", response_model=InspectResponse)
def inspect_endpoint(payload: InspectRequest) -> InspectResponse:
    """Return a ranked outline, snapshot_id, and warnings for a URL."""
    try:
        return inspect_page(url=payload.url, query=payload.query, account=payload.account)
    except ValueError as exc:
        logger.warning("POST /inspect 400 for %s: %s", payload.url, exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        logger.warning("inspect upstream_status=%s url=%s", status, payload.url)
        if status in (401, 403, 429):
            mark_bad_host(payload.url, 600.0)
            code = "login_required" if status in (401, 403) else "other"
        elif status == 404:
            code = "not_found"
        else:
            mark_bad_host(payload.url, 120.0)
            code = "other"
        return _failed_inspect_response(
            payload.url,
            code=code,
            detail=f"Upstream returned HTTP {status}; skipped.",
        )
    except httpx.HTTPError as exc:
        logger.warning("inspect fetch_failed url=%s err=%s: %s", payload.url, type(exc).__name__, exc)
        mark_bad_host(payload.url, 120.0)
        return _failed_inspect_response(
            payload.url,
            code="other",
            detail=f"Upstream fetch failed ({type(exc).__name__}); skipped.",
        )
