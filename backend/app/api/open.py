"""FastAPI router for /open."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException

from app.models import OpenRequest, OpenResponse
from app.services.pipeline import open_slice

router = APIRouter(tags=["open"])


@router.post("/open", response_model=OpenResponse)
def open_endpoint(payload: OpenRequest) -> OpenResponse:
    """Return a token-budgeted section slice from a cached or fetched page."""
    try:
        return open_slice(
            url=payload.url,
            slice_id=payload.slice_id,
            snapshot_id=payload.snapshot_id,
            query=payload.query,
            max_tokens=payload.max_tokens,
            account=payload.account,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Upstream returned HTTP {exc.response.status_code}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Upstream fetch failed: {exc}") from exc
