"""FastAPI router for /find."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException

from app.models import FindRequest, FindResponse
from app.services.pipeline import find_pages

router = APIRouter(tags=["find"])


@router.post("/find", response_model=FindResponse)
def find_endpoint(payload: FindRequest) -> FindResponse:
    """Search for ranked URLs with date, trust score, and fit rationale."""
    try:
        return find_pages(
            query=payload.query,
            role=payload.role,
            freshness=payload.freshness,
            max_results=payload.max_results,
            source=payload.source,
            account=payload.account,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Search provider returned HTTP {exc.response.status_code}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Search request failed: {exc}") from exc
