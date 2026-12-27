"""FastAPI application entrypoint for AgentSeek."""

from __future__ import annotations

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.answer_evidence import router as answer_evidence_router
from app.api.find import router as find_router
from app.api.inspect import router as inspect_router
from app.api.open import router as open_router

load_dotenv()

app = FastAPI(
    title="AgentSeek API",
    version="0.1.0",
    description="Give an agent only the parts of a page it needs to answer correctly.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(find_router)
app.include_router(inspect_router)
app.include_router(open_router)

# Member 2 frontend calls /api/find, /api/inspect, /api/open
app.include_router(find_router, prefix="/api")
app.include_router(inspect_router, prefix="/api")
app.include_router(open_router, prefix="/api")
app.include_router(answer_evidence_router, prefix="/api")


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """Return both agent-search/1 error object and FastAPI detail."""
    code_map = {
        400: "blocked",
        404: "not_found",
        422: "unsupported",
        502: "internal",
        503: "internal",
    }
    error_code = code_map.get(exc.status_code, "internal")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {"code": error_code, "message": str(exc.detail)},
            "detail": exc.detail,
        },
    )


@app.get("/health")
def health() -> dict[str, str]:
    """Basic health check."""
    return {"status": "ok"}
