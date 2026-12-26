"""FastAPI application entrypoint for AgentSeek."""

from __future__ import annotations

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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


@app.get("/health")
def health() -> dict[str, str]:
    """Basic health check."""
    return {"status": "ok"}
