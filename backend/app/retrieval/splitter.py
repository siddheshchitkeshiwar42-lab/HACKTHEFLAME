"""Markdown section splitter preserving heading paths, intact tables, and sentence bounds."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.metrics.tokens import count_tokens

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^(`{3,}|~{3,})")
_MAX_PROSE_SLICE_TOKENS = 550
_SENTENCE_SPLIT_RE = re.compile(
    r"(?<!\bU\.S)(?<!\bF\.3d)(?<!\bF\.2d)(?<!\bInc)(?<!\bCorp)(?<!\bLtd)(?<!\bCo)(?<!\bMr)(?<!\bMrs)(?<!\bDr)(?<!\bNo)(?<!\bv)(?<!\be\.g)(?<!\bi\.e)(?<=[.!?])\s+(?=[A-Z0-9\"'(])"
)


@dataclass
class Section:
    slice_id: str
    heading: str
    heading_path: list[str]
    level: int
    text: str
    token_count: int
    kind: str = "section"


def _detect_kind(text: str) -> str:
    if "|" in text and "---" in text:
        return "table"
    return "section"


def _split_long_prose(body: str, max_tokens: int = _MAX_PROSE_SLICE_TOKENS) -> list[str]:
    """Split oversized prose into overlapping sentence-aligned chunks."""
    if _detect_kind(body) == "table" or count_tokens(body) <= max_tokens:
        return [body]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        if count_tokens(para) > max_tokens and not para.lstrip().startswith(("```", "~~~", "|")):
            units.extend(s.strip() for s in _SENTENCE_SPLIT_RE.split(para) if s.strip())
        else:
            units.append(para)

    chunks: list[str] = []
    current: list[str] = []
    used = 0
    for unit in units:
        tok = count_tokens(unit)
        if current and used + tok > max_tokens:
            chunks.append("\n\n".join(current))
            # Keep last unit as small context overlap
            overlap = current[-1] if count_tokens(current[-1]) <= 90 else ""
            current = [overlap, unit] if overlap else [unit]
            used = sum(count_tokens(c) for c in current)
        else:
            current.append(unit)
            used += tok
    if current:
        chunks.append("\n\n".join(current))
    return chunks if chunks else [body]


def split_markdown(markdown: str) -> list[Section]:
    """Split Markdown into sections, preserving heading paths and splitting oversized prose."""
    if not markdown or not markdown.strip():
        return []

    sections: list[Section] = []
    heading_stack: list[tuple[int, str]] = []

    current_heading = "(intro)"
    current_level = 0
    current_path: list[str] = ["(intro)"]
    current_raw_heading: str | None = None
    body_lines: list[str] = []

    in_fence = False
    fence_char = ""
    fence_len = 0

    def flush_section() -> None:
        body = "\n".join(body_lines).strip()
        if not body:
            return
        chunks = _split_long_prose(body)
        for idx, chunk in enumerate(chunks):
            full_text = f"{current_raw_heading}\n\n{chunk}" if current_raw_heading else chunk
            slice_id = f"s{len(sections)}"
            heading_label = current_heading if len(chunks) == 1 else f"{current_heading} ({idx + 1}/{len(chunks)})"
            sections.append(
                Section(
                    slice_id=slice_id,
                    heading=heading_label,
                    heading_path=list(current_path),
                    level=current_level,
                    text=full_text,
                    token_count=count_tokens(full_text),
                    kind=_detect_kind(full_text),
                )
            )

    for line in markdown.splitlines():
        stripped = line.lstrip()
        fence_match = _FENCE_RE.match(stripped)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
                fence_char = ""
                fence_len = 0
            body_lines.append(line)
            continue

        if not in_fence:
            heading_match = _HEADING_RE.match(line)
            if heading_match:
                flush_section()
                body_lines = []

                level = len(heading_match.group(1))
                title = heading_match.group(2).strip()

                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, title))

                current_heading = title
                current_level = level
                current_path = [h for _, h in heading_stack]
                current_raw_heading = f"{'#' * level} {title}"
                continue

        body_lines.append(line)

    flush_section()
    return sections
