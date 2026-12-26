"""Unit tests for BM25 section ranking and token-budgeted evidence selection."""

from app.retrieval.ranker import rank_sections
from app.retrieval.selector import select_within_budget
from app.retrieval.splitter import split_markdown


def test_rank_sections_puts_matching_heading_near_top() -> None:
    md = """# Overview

General introduction to virtual environments.

## Creating virtual environments

Run python -m venv .venv to create an environment.

## Removing environments

Delete the directory when done.
"""
    sections = split_markdown(md)
    ranked = rank_sections(sections, "how to create virtual environments")
    assert ranked[0].section.heading == "Creating virtual environments"
    assert ranked[0].score > ranked[-1].score


def test_rank_sections_handles_single_section() -> None:
    sections = split_markdown("# Only Section\n\nConfigure timeout and retries.")
    ranked = rank_sections(sections, "timeout")
    assert len(ranked) == 1
    assert ranked[0].score > 0


def test_select_within_budget_returns_complete_when_under_limit() -> None:
    sections = split_markdown("## Small\n\nShort explanation.")
    result = select_within_budget(sections[0], max_tokens=200, query="explanation")
    assert result.evidence_status == "complete"
    assert result.token_count <= 200
    assert "Short explanation." in result.text


def test_select_within_budget_keeps_conditions_and_fits_budget() -> None:
    md = """## Rate Limits

Standard API requests allow 60 calls per minute for free tier users.

You can pass an API key in the Authorization header for every request.

Some filler paragraph about general dashboard metrics and logging history that is not relevant.

Another filler paragraph describing billing invoices and account preferences in detail.

Important: Requests must not exceed 2 MB, unless you use the batch endpoint; otherwise a 413 error is raised.
"""
    sections = split_markdown(md)
    sec = sections[0]
    assert sec.token_count > 65

    result = select_within_budget(sec, max_tokens=65, query="API requests")
    assert result.evidence_status == "partial"
    assert result.token_count <= 65
    assert result.kept_conditions >= 1
    assert "must not exceed 2 MB" in result.text


def test_rank_sections_preserves_compound_identifiers() -> None:
    md = """## Character Sets

| Name | MIBenum |
| --- | --- |
| UTF-16BE | 1013 |
| UTF-16LE | 1014 |
| UTF-32BE | 1018 |

## Notes

General encoding overview.
"""
    sections = split_markdown(md)
    ranked = rank_sections(sections, "MIBenum for UTF-16BE")
    assert ranked[0].section.heading == "Character Sets"
    assert ranked[0].score > ranked[-1].score


def test_select_within_budget_keeps_markdown_table_header_and_matching_row() -> None:
    rows = "\n".join(f"| Country {i} | {i} | {i * 2} | {i * 3} |" for i in range(1, 20))
    md = f"""## Medal Table

| Country | Gold | Silver | Bronze |
| --- | --- | --- | --- |
{rows}
| France | 8 | 5 | 16 |
"""
    sections = split_markdown(md)
    sec = sections[0]
    result = select_within_budget(sec, max_tokens=95, query="France bronze medals")
    assert result.token_count <= 95
    assert "| Country | Gold | Silver | Bronze |" in result.text
    assert "| --- | --- | --- | --- |" in result.text
    assert "| France | 8 | 5 | 16 |" in result.text


def test_select_within_budget_prefers_complete_sentence_for_exact_quote() -> None:
    md = """## Majority Opinion

Background context discussing the procedural history of the case over several decades and earlier lower court filings that are not the holding. Another sentence summarizes the parties' briefs and oral arguments presented to the court earlier in the term. We conclude that separate educational facilities are inherently unequal. Additional remarks describe later administrative proceedings.
"""
    sections = split_markdown(md)
    sec = sections[0]
    result = select_within_budget(sec, max_tokens=60, query="separate educational facilities inherently unequal")
    assert result.token_count <= 60
    assert "We conclude that separate educational facilities are inherently unequal." in result.text

