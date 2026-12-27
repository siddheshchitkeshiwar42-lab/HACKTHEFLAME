"""FastAPI router for multi-hop /api/answer-evidence."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.retrieval.multihop import Slot, retrieve

router = APIRouter(tags=["answer-evidence"])


class SlotInput(BaseModel):
    id: str
    query: str
    must: list[str] = Field(default_factory=list)
    kind: str = "text"
    depends_on: list[str] = Field(default_factory=list)


class AnswerEvidenceRequest(BaseModel):
    question: str
    slots: list[SlotInput] = Field(default_factory=list)
    max_tokens: int = Field(default=1200, ge=50, le=4000)


@router.post("/answer-evidence")
def answer_evidence_endpoint(payload: AnswerEvidenceRequest) -> dict:
    """Return one cited passage per required fact across multiple Wikipedia pages."""
    slots = [
        Slot(id=s.id, query=s.query, must=s.must, kind=s.kind, depends_on=s.depends_on)
        for s in payload.slots
    ]
    if not slots:
        if not payload.question.strip():
            raise HTTPException(status_code=400, detail="question or slots must be provided")
        slots = [Slot(id="h1", query=payload.question.strip())]
    return retrieve(slots, budget=payload.max_tokens)

