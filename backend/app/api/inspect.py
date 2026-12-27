"""FastAPI router for /inspect."""

from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, HTTPException

from app.models import InspectRequest, InspectResponse
from app.services.pipeline import inspect_page

logger = logging.getLogger("agentseek")
router = APIRouter(tags=["inspect"])


@router.post("/inspect", response_model=InspectResponse)
def inspect_endpoint(payload: InspectRequest) -> InspectResponse:
    """Return a ranked outline, snapshot_id, and warnings for a URL."""
    try:
        return inspect_page(url=payload.url, query=payload.query, account=payload.account)
    except ValueError as exc:
        logger.warning("POST /inspect 400 for %s: %s", payload.url, exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Upstream returned HTTP {exc.response.status_code}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Upstream fetch failed: {exc}") from exc
