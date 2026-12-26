"""Prototype CLI for Steps 1-2: fetch, clean, split by heading path, and count tokens."""

from __future__ import annotations

import sys

from app.extraction.cleaner import clean_html
from app.extraction.fetcher import fetch_html
from app.retrieval.splitter import split_markdown


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python try_pipeline.py <url> [--full]", file=sys.stderr)
        return 1

    url = sys.argv[1]
    show_full = "--full" in sys.argv[2:]

    try:
        fetched = fetch_html(url)
        cleaned = clean_html(
            html=fetched.html,
            final_url=fetched.final_url,
            url=fetched.url,
            warnings=fetched.warnings,
        )
        sections = split_markdown(cleaned.markdown)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"URL:          {cleaned.final_url}")
    print(f"Title:        {cleaned.title or '(none)'}")
    print(f"Raw tokens:   {cleaned.raw_tokens}")
    print(f"Clean tokens: {cleaned.clean_tokens}")
    print(f"Sections:     {len(sections)}")
    if cleaned.warnings:
        print(f"Warnings:     {'; '.join(cleaned.warnings)}")

    print("\nOutline:")
    for sec in sections:
        path_str = " > ".join(sec.heading_path)
        print(f"  [{sec.slice_id}] ({sec.token_count} tok) {path_str}")

    if show_full and sections:
        print("\n--- First 3 sections ---")
        for sec in sections[:3]:
            print(f"\n[{sec.slice_id}] {' > '.join(sec.heading_path)}")
            print(sec.text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
