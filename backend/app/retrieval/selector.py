"""Token-budgeted passage selector that preserves conditions and exceptions."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.metrics.tokens import count_tokens
from app.retrieval.splitter import Section

_WORD_RE = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*|[a-z0-9]+")
_SPLIT_PART_RE = re.compile(r"[a-z0-9]+")
_SENTENCE_SPLIT_RE = re.compile(
    r"(?<!\bU\.S)(?<!\bF\.3d)(?<!\bF\.2d)(?<!\bInc)(?<!\bCorp)(?<!\bLtd)(?<!\bCo)(?<!\bMr)(?<!\bMrs)(?<!\bDr)(?<!\bNo)(?<!\bv)(?<!\be\.g)(?<!\bi\.e)(?<=[.!?])\s+(?=[A-Z0-9\"'(])"
)
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$")
_CONDITION_RE = re.compile(
    r"\b("
    r"except|exception|unless|only if|provided that|warning|caution|"
    r"important|deprecated|must not|must|cannot|never|requires|"
    r"limitation|caveat|availability|not supported|do not|shall not|forbidden"
    r")\b",
    re.IGNORECASE,
)


@dataclass
class SelectedEvidence:
    text: str
    token_count: int
    max_tokens: int
    evidence_status: str  # "complete" | "partial" | "insufficient"
    kept_conditions: int


def _split_blocks(text: str) -> list[str]:
    """Split text into paragraph/code blocks without breaking fenced code blocks."""
    blocks: list[str] = []
    current: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            ch = stripped[0]
            run = len(stripped) - len(stripped.lstrip(ch))
            if not in_fence:
                in_fence = True
                fence_char = ch
                fence_len = run
            elif ch == fence_char and run >= fence_len:
                in_fence = False
            current.append(line)
            continue

        if not in_fence and not line.strip():
            if current:
                blocks.append("\n".join(current).strip())
                current = []
        else:
            current.append(line)

    if current:
        blocks.append("\n".join(current).strip())

    return [b for b in blocks if b]


def _is_condition_block(block: str) -> bool:
    return bool(_CONDITION_RE.search(block))


def _extract_terms(text: str) -> set[str]:
    lower = text.lower()
    terms = set(_WORD_RE.findall(lower))
    terms.update(_SPLIT_PART_RE.findall(lower))
    return terms


def _is_markdown_table(block: str) -> bool:
    lines = [ln for ln in block.splitlines() if ln.strip()]
    return len(lines) >= 2 and "|" in lines[0] and bool(_TABLE_SEP_RE.match(lines[1]))


def _trim_table_by_rows(block: str, remaining_tokens: int, query_terms: set[str]) -> str:
    """Keep table header + separator row and the highest-scoring complete rows within budget."""
    lines = [ln for ln in block.splitlines() if ln.strip()]
    if len(lines) < 3:
        return ""
    header = lines[:2]
    data_rows = lines[2:]
    header_text = "\n".join(header)
    used = count_tokens(header_text)
    if used >= remaining_tokens:
        return ""

    scored_rows: list[tuple[int, float, str, int]] = []
    for i, row in enumerate(data_rows):
        row_terms = _extract_terms(row)
        overlap = (len(row_terms & query_terms) / len(query_terms)) if query_terms else 0.0
        scored_rows.append((i, overlap, row, count_tokens(row)))

    picked: set[int] = set()
    for i, _score, _row, tok in sorted(scored_rows, key=lambda item: (-item[1], item[0])):
        if used + tok + 1 <= remaining_tokens:
            picked.add(i)
            used += tok + 1

    if not picked:
        return ""
    return "\n".join([*header, *(data_rows[i] for i in sorted(picked))])


def _trim_prose_by_sentences(block: str, remaining_tokens: int, query_terms: set[str]) -> str:
    """Select complete high-relevance or condition sentences within budget."""
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(block) if s.strip()]
    if len(sentences) <= 1:
        return ""

    scored_sents: list[tuple[int, float, str, int]] = []
    for i, sent in enumerate(sentences):
        terms = _extract_terms(sent)
        rel = (len(terms & query_terms) / len(query_terms)) if query_terms else 0.0
        cond_boost = 0.25 if _is_condition_block(sent) else 0.0
        scored_sents.append((i, rel * 2.0 + cond_boost + (0.05 if i == 0 else 0.0), sent, count_tokens(sent)))

    picked: set[int] = set()
    used = 0
    top_idx = sorted(scored_sents, key=lambda item: (-item[1], item[0]))
    for i, _score, _sent, tok in top_idx:
        if used + tok + 1 <= remaining_tokens:
            picked.add(i)
            used += tok + 1
            # Keep +/-1 neighboring sentence around the top deciding sentence when room permits
            if i == top_idx[0][0]:
                for neighbor in (i - 1, i + 1):
                    if 0 <= neighbor < len(sentences) and neighbor not in picked:
                        ntok = count_tokens(sentences[neighbor])
                        if used + ntok + 1 <= remaining_tokens:
                            picked.add(neighbor)
                            used += ntok + 1

    if not picked:
        return ""
    return " ".join(sentences[i] for i in sorted(picked))


def _query_overlap_score(block: str, query_terms: set[str]) -> float:
    if not query_terms:
        return 0.0
    words = _extract_terms(block)
    if not words:
        return 0.0
    return len(words & query_terms) / len(query_terms)


def select_within_budget(
    section: Section,
    max_tokens: int,
    query: str = "",
) -> SelectedEvidence:
    """Select evidence from a section within max_tokens while keeping conditions/exceptions."""
    if max_tokens <= 0:
        return SelectedEvidence(
            text="",
            token_count=0,
            max_tokens=max_tokens,
            evidence_status="insufficient",
            kept_conditions=0,
        )

    if section.token_count <= max_tokens:
        cond_count = sum(1 for b in _split_blocks(section.text) if _is_condition_block(b))
        return SelectedEvidence(
            text=section.text,
            token_count=section.token_count,
            max_tokens=max_tokens,
            evidence_status="complete",
            kept_conditions=cond_count,
        )

    blocks = _split_blocks(section.text)
    if not blocks:
        return SelectedEvidence(
            text="",
            token_count=0,
            max_tokens=max_tokens,
            evidence_status="insufficient",
            kept_conditions=0,
        )

    # Keep leading heading block if present
    has_heading = blocks[0].startswith("#")
    heading_block = blocks[0] if has_heading else ""
    body_blocks = blocks[1:] if has_heading else blocks

    query_terms = _extract_terms(query) if query else set()

    # Score body blocks: prioritize query relevance, with a moderate boost for conditions
    scored: list[tuple[int, float, bool, str, int]] = []
    for idx, block in enumerate(body_blocks):
        is_cond = _is_condition_block(block)
        rel = _query_overlap_score(block, query_terms)
        priority = (rel * 2.0) + (0.25 if is_cond else 0.0) + (0.05 if idx == 0 else 0.0)
        tok = count_tokens(block)
        scored.append((idx, priority, is_cond, block, tok))

    # Select highest-priority blocks within token budget
    used_tokens = count_tokens(heading_block) if heading_block else 0
    ellipsis_overhead = count_tokens("...") + 2
    selected_indices: set[int] = set()
    truncated_blocks: dict[int, str] = {}
    kept_conditions = 0

    for idx, _prio, is_cond, block, tok in sorted(
        scored, key=lambda item: (-item[1], item[0])
    ):
        extra = tok + ellipsis_overhead
        if used_tokens + extra <= max_tokens:
            selected_indices.add(idx)
            used_tokens += tok + 2
            if is_cond:
                kept_conditions += 1
        elif max_tokens - used_tokens >= 40:
            # Prefer row-safe table trimming or sentence-safe prose trimming
            remaining = max_tokens - used_tokens - ellipsis_overhead
            if remaining > 15:
                partial = ""
                if _is_markdown_table(block):
                    partial = _trim_table_by_rows(block, remaining, query_terms)
                elif not block.lstrip().startswith(("```", "~~~")):
                    partial = _trim_prose_by_sentences(block, remaining, query_terms)
                if not partial and not _is_markdown_table(block):
                    words = block.split()
                    for w in words:
                        cand = f"{partial} {w}".strip()
                        if count_tokens(cand) > remaining:
                            break
                        partial = cand
                    if partial:
                        partial = f"{partial}..."
                if partial:
                    selected_indices.add(idx)
                    truncated_blocks[idx] = partial
                    used_tokens += count_tokens(partial) + 2
                    if is_cond:
                        kept_conditions += 1
            break

    if not selected_indices:
        # Fallback: truncate the highest-priority body block to fit
        best = max(scored, key=lambda item: (item[1], -item[0]))
        prefix = f"{heading_block}\n\n" if heading_block else ""
        words = best[3].split()
        truncated = ""
        for w in words:
            candidate = f"{prefix}{truncated} {w}".strip()
            if count_tokens(candidate) > max_tokens:
                break
            truncated = f"{truncated} {w}".strip()
        final_text = f"{prefix}{truncated}".strip()
        final_tokens = count_tokens(final_text)
        return SelectedEvidence(
            text=final_text,
            token_count=final_tokens,
            max_tokens=max_tokens,
            evidence_status="partial" if truncated else "insufficient",
            kept_conditions=1 if (truncated and best[2]) else 0,
        )

    # Reconstruct in original document order
    parts: list[str] = []
    if heading_block:
        parts.append(heading_block)

    prev_idx = -1
    for idx in sorted(selected_indices):
        if prev_idx != -1 and idx > prev_idx + 1:
            parts.append("...")
        elif prev_idx == -1 and idx > 0 and heading_block:
            parts.append("...")
        parts.append(truncated_blocks.get(idx, body_blocks[idx]))
        prev_idx = idx

    if prev_idx < len(body_blocks) - 1:
        parts.append("...")

    final_text = "\n\n".join(parts)
    final_tokens = count_tokens(final_text)

    # Safety trim if joining overhead pushed just over max_tokens
    while final_tokens > max_tokens and len(selected_indices) > 1:
        drop_idx = min(
            selected_indices,
            key=lambda i: next(s[1] for s in scored if s[0] == i),
        )
        selected_indices.remove(drop_idx)
        parts = [heading_block] if heading_block else []
        for idx in sorted(selected_indices):
            parts.append(truncated_blocks.get(idx, body_blocks[idx]))
        final_text = "\n\n".join(parts)
        final_tokens = count_tokens(final_text)

    return SelectedEvidence(
        text=final_text,
        token_count=final_tokens,
        max_tokens=max_tokens,
        evidence_status="partial",
        kept_conditions=kept_conditions,
    )
