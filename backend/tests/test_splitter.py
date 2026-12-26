"""Unit tests for URL safety validation and Markdown heading-path splitting."""

import pytest

from app.extraction.fetcher import validate_public_url
from app.retrieval.splitter import split_markdown


def test_validate_public_url_blocks_unsafe_targets() -> None:
    with pytest.raises(ValueError):
        validate_public_url("file:///etc/passwd")
    with pytest.raises(ValueError):
        validate_public_url("http://localhost:8000/docs")
    with pytest.raises(ValueError):
        validate_public_url("http://127.0.0.1/admin")
    with pytest.raises(ValueError):
        validate_public_url("http://10.0.0.1/internal")


def test_split_markdown_preserves_heading_paths() -> None:
    md = """# Guide

Intro paragraph.

## Setup

Install deps.

### Windows

Run powershell.

## Usage

Run the CLI.
"""
    sections = split_markdown(md)
    assert [s.slice_id for s in sections] == ["s0", "s1", "s2", "s3"]
    assert [s.heading_path for s in sections] == [
        ["Guide"],
        ["Guide", "Setup"],
        ["Guide", "Setup", "Windows"],
        ["Guide", "Usage"],
    ]
    assert all(s.token_count > 0 for s in sections)


def test_split_markdown_ignores_comments_in_code_fences() -> None:
    md = """# Example

```python
# This is a Python comment, not an H1
def hello():
    pass
```

## Next Section

More text.
"""
    sections = split_markdown(md)
    assert len(sections) == 2
    assert sections[0].heading_path == ["Example"]
    assert "# This is a Python comment, not an H1" in sections[0].text
    assert sections[1].heading_path == ["Example", "Next Section"]


def test_split_markdown_skips_empty_parent_heading_but_keeps_path() -> None:
    md = """# Top Title

## First Sub

Content here.
"""
    sections = split_markdown(md)
    assert len(sections) == 1
    assert sections[0].heading_path == ["Top Title", "First Sub"]
