"""Step 5: Evaluate fetch -> clean -> split -> rank -> select across 10 real pages."""

from __future__ import annotations

from dataclasses import dataclass

from app.extraction.cleaner import clean_html
from app.extraction.fetcher import fetch_html
from app.retrieval.ranker import rank_sections
from app.retrieval.selector import select_within_budget
from app.retrieval.splitter import split_markdown


@dataclass
class EvalCase:
    name: str
    url: str
    query: str
    expected: str
    max_tokens: int = 500


CASES: list[EvalCase] = [
    EvalCase("python-venv", "https://docs.python.org/3/library/venv.html", "EnvBuilder class", "EnvBuilder"),
    EvalCase("python-sqlite3", "https://docs.python.org/3/library/sqlite3.html", "sqlite3 connect", "sqlite3.connect"),
    EvalCase("python-json", "https://docs.python.org/3/library/json.html", "json dumps", "json.dumps"),
    EvalCase("fastapi-first-steps", "https://fastapi.tiangolo.com/tutorial/first-steps/", "create FastAPI instance", "FastAPI()"),
    EvalCase("httpx-quickstart", "https://www.python-httpx.org/quickstart/", "Client", "httpx"),
    EvalCase("pep-405", "https://peps.python.org/pep-0405/", "pyvenv.cfg", "pyvenv.cfg"),
    EvalCase("sqlite-createtable", "https://sqlite.org/lang_createtable.html", "PRIMARY KEY", "PRIMARY KEY"),
    EvalCase("httpbin-html", "https://httpbin.org/html", "Moby-Dick", "Herman Melville"),
    EvalCase("wiki-bm25", "https://en.wikipedia.org/wiki/BM25", "ranking function", "Okapi"),
    EvalCase("mdn-429", "https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/429", "Retry-After header", "Retry-After"),
]


def run_eval() -> None:
    passed = 0
    for idx, case in enumerate(CASES, 1):
        try:
            fetched = fetch_html(case.url)
            cleaned = clean_html(fetched.html, fetched.final_url, fetched.url, fetched.warnings)
            sections = split_markdown(cleaned.markdown)
            ranked = rank_sections(sections, case.query)
        except Exception as exc:
            print(f"[{idx:02d}] {case.name}: FETCH/EXTRACT ERROR -> {exc}")
            continue

        needle = case.expected.lower()
        in_clean = needle in cleaned.markdown.lower()

        if not ranked:
            print(f"[{idx:02d}] {case.name}: FAIL at splitting (0 sections, in_clean={in_clean})")
            continue

        top = ranked[0]
        selected = select_within_budget(top.section, max_tokens=case.max_tokens, query=case.query)
        in_top_section = needle in top.section.text.lower()
        in_selected = needle in selected.text.lower()

        if in_selected:
            status = "PASS"
            passed += 1
        elif not in_clean:
            status = "FAIL(extraction)"
        elif not in_top_section:
            # Check if any other section has it
            any_sec = any(needle in r.section.text.lower() for r in ranked)
            status = "FAIL(ranking)" if any_sec else "FAIL(splitting)"
        else:
            status = "FAIL(selection)"

        path_str = " > ".join(top.section.heading_path)
        print(
            f"[{idx:02d}] {case.name:20s} | {status:16s} | "
            f"raw={cleaned.raw_tokens:5d} clean={cleaned.clean_tokens:5d} sec={len(sections):2d} | "
            f"top=[{top.section.slice_id}] score={top.score:.3f} ({selected.token_count}/{case.max_tokens} tok, {selected.evidence_status}) | "
            f"path={path_str[:55]}"
        )
        if cleaned.warnings:
            print(f"     warnings: {'; '.join(cleaned.warnings)}")

    print(f"\nSummary: {passed}/{len(CASES)} passed")


if __name__ == "__main__":
    run_eval()
