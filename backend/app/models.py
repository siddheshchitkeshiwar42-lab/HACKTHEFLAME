"""Pydantic request and response models for AgentSeek (agent-search/1 + frontend)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class WarningItem(BaseModel):
    code: str = Field(
        default="other",
        description="login_required | not_found | outdated | injection | partial | other",
    )
    detail: str = Field(default="", max_length=300)


class FindRequest(BaseModel):
    contract: str | None = Field(default=None, description="Optional contract version, e.g. agent-search/1")
    query: str = Field(..., description="Search query")
    role: str | None = Field(default="", description="Agent role or intent")
    freshness: str | dict[str, Any] | None = Field(
        default=None,
        description="Freshness filter: 'any'|'day'|'week'|'month'|'year' or {max_age_days: int}",
    )
    max_results: int = Field(default=10, ge=1, le=20, description="Maximum number of results to return")
    source: dict[str, Any] | None = Field(default=None, description="Optional {search_url} for test-site search")
    account: dict[str, Any] | None = Field(default=None, description="Optional benchmark site auth")


class FindResultItem(BaseModel):
    url: str
    title: str
    date: str | None = None
    trust: float
    why: str
    snippet: str = ""
    published_date: str | None = None
    source_date: str | None = None
    trust_score: float = 0.5
    why_it_fits: str = ""


class FindResponse(BaseModel):
    query: str
    provider: str
    results: list[FindResultItem]
    response_tokens: int
    warnings: list[WarningItem] = Field(default_factory=list)


class InspectRequest(BaseModel):
    contract: str | None = Field(default=None)
    url: str = Field(..., description="Public HTTP/HTTPS URL to inspect")
    query: str = Field(default="", description="Agent query used to rank sections")
    account: dict[str, Any] | None = Field(default=None)


class OutlineItem(BaseModel):
    slice_id: str
    kind: str = "section"
    title: str = ""
    tokens: int = 0
    heading: str = ""
    heading_path: list[str] = Field(default_factory=list)
    level: int = 1
    score: float = 0.0
    relevance_score: float = 0.0
    summary: str = ""
    token_count: int = 0


class InspectResponse(BaseModel):
    url: str
    final_url: str
    title: str | None
    snapshot_id: str
    outline: list[OutlineItem]
    sections: list[OutlineItem] = Field(default_factory=list)
    raw_tokens: int
    clean_tokens: int
    response_tokens: int
    warnings: list[WarningItem] = Field(default_factory=list)


class OpenRequest(BaseModel):
    contract: str | None = Field(default=None)
    url: str = Field(..., description="Public HTTP/HTTPS URL")
    slice_id: str = Field(..., description="Section slice_id returned by inspect")
    snapshot_id: str | None = Field(default=None, description="Snapshot ID from inspect")
    query: str = Field(default="", description="Query to prioritize relevant passages within budget")
    max_tokens: int = Field(default=800, ge=1, le=8000, description="Maximum tokens to return")
    account: dict[str, Any] | None = Field(default=None)


class OpenResponse(BaseModel):
    url: str
    snapshot_id: str
    slice_id: str
    kind: str = "section"
    content: str = ""
    date: str | None = None
    heading: str = ""
    heading_path: list[str] = Field(default_factory=list)
    text: str = ""
    token_count: int = 0
    returned_tokens: int = 0
    original_tokens: int = 0
    token_reduction_percent: float = 0.0
    max_tokens: int = 800
    evidence_status: str = "complete"
    kept_conditions: int = 0
    warnings: list[WarningItem] = Field(default_factory=list)
