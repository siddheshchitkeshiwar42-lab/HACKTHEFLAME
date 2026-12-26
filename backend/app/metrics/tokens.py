"""Token counting utilities using tiktoken."""

from __future__ import annotations

import tiktoken

_ENCODING = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    """Count tokens in text using tiktoken cl100k_base."""
    if not text:
        return 0
    return len(_ENCODING.encode(text))
