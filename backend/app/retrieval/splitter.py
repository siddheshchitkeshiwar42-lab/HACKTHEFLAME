"""Markdown section splitter that preserves hierarchical heading paths."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.metrics.tokens import count_tokens

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^(`{3,}|~{3,})")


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


def split_markdown(markdown: str) -> list[Section]:
    """Split Markdown into sections, preserving each section's full heading path."""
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
        full_text = f"{current_raw_heading}\n\n{body}" if current_raw_heading else body
        slice_id = f"s{len(sections)}"
        sections.append(
            Section(
                slice_id=slice_id,
                heading=current_heading,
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
