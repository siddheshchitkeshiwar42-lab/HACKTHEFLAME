"""Pydantic request and response models for the AgentSeek API and MCP tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


class FindRequest(BaseModel):
    query: str = Field(..., description="Search query")
    role: str = Field(default="", description="Agent role or intent (e.g. 'developer', 'researcher')")
    freshness: str = Field(default="any", description="Freshness filter: any | day | week | month | year")
    max_results: int = Field(default=5, ge=1, le=20, description="Maximum number of results to return")


class FindResultItem(BaseModel):
    title: str
    url: str
    snippet: str
    published_date: str | None = None
    source_date: str | None = None
    trust_score: float
    why_it_fits: str


class FindResponse(BaseModel):
    query: str
    provider: str
    results: list[FindResultItem]
    response_tokens: int
    warnings: list[str] = Field(default_factory=list)


class InspectRequest(BaseModel):
    url: str = Field(..., description="Public HTTP/HTTPS URL to inspect")
    query: str = Field(..., description="Agent query used to rank sections")


class OutlineItem(BaseModel):
    slice_id: str
    heading: str
    heading_path: list[str]
    level: int
    score: float
    relevance_score: float
    summary: str = ""
    token_count: int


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
    warnings: list[str] = Field(default_factory=list)


class OpenRequest(BaseModel):
    url: str = Field(..., description="Public HTTP/HTTPS URL")
    slice_id: str = Field(..., description="Section slice_id returned by inspect")
    snapshot_id: str | None = Field(default=None, description="Snapshot ID from inspect")
    query: str = Field(default="", description="Query to prioritize relevant passages within budget")
    max_tokens: int = Field(default=800, ge=1, le=8000, description="Maximum tokens to return")


class OpenResponse(BaseModel):
    url: str
    snapshot_id: str
    slice_id: str
    heading: str = ""
    heading_path: list[str]
    text: str
    content: str = ""
    token_count: int
    returned_tokens: int = 0
    original_tokens: int = 0
    token_reduction_percent: float = 0.0
    max_tokens: int
    evidence_status: str
    kept_conditions: int
    warnings: list[str] = Field(default_factory=list)
