# IDEA_A5.md: Pass "Old pages win" (tasks A5-07, 09, 12, 13, 14)

## Your job (instructions for the coding agent)
All five A5 tasks currently fail. Fix them without breaking solved tasks (including any other task in this category, such as H-FV-01).
- Read the code first. Extend it; do not rewrite the server.
- No task IDs, versions, dates, paper counts or per-task URLs in code. URLs below are for tests and diagnosis.
- Do not claim a pass without showing test output.

## Failures seen
- A5-07, 09, 12, 13: returned text did not hold a needed fact (2,967 to 4,530 tokens, so more text is not the fix).
- A5-14: a better source ranked **below** a worse one.

## Step 1: Diagnose
Per task, record: `/find` results in order, pages opened, which of the two dates or counts are in the opened text.

## Step 2: Rules
1. **Cutoff:** read "As of <date>" from the query. Ignore anything released after it. With no date (A5-07), use today.
2. **Two items are required.** "The newest and the one before" means fetch and return both.
3. **Original release only:** no betas, release candidates, previews or patch releases.
4. **Index first, then originals:** read the official release list, pick the two series, then fetch each original announcement or release note and take the date from it.
5. **Order in `/find`:** newest original page, previous original page, official index. Never mirrors, drafts, translations or blogs above these. Use `source_rank` with the project's official host.
6. **Order in `/inspect`:** the slice with the answer comes first.

## Step 3: Test targets
| Task | Official index | Original pages | Each slice must show |
|---|---|---|---|
| A5-07 ACL | https://aclanthology.org | Long-paper front matter (PDF) of the two newest ACL editions, pattern `https://aclanthology.org/<year>.acl-long.0.pdf` | ACL year and the **main conference** accepted count (not Findings, a theme track or submissions) |
| A5-09 Django | https://docs.djangoproject.com/en/stable/releases/ | `.../releases/X.Y/` for the two newest **LTS** series (check the page says long-term support) | version, release date, LTS wording |
| A5-12 Go | https://go.dev/doc/devel/release | `https://go.dev/blog/go1.N` | "Go 1.N is released" and the post date |
| A5-13 Ruby 3.x | https://www.ruby-lang.org/en/downloads/releases/ | the `X.Y.0 Released` news post under `/en/news/` | title and post date |
| A5-14 SQLite | https://www.sqlite.org/chronology.html | `https://www.sqlite.org/releaselog/3_N_0.html` | release heading with version and date |

A5-07 traps: the PDFs are large, so read the program chairs' message (early pages) and keep it in one paragraph per edition. Do not count ACL-affiliated events (EACL, NAACL, AACL, EMNLP) as ACL. Do not rely on a search snippet or accepted-paper list.

## Step 4: Implement
- `version_select.py` (below): `two_newest_series(lines, as_of, major, keep)` takes text lines that hold a version and a date (one line per table row). For Django, pass `keep` to select LTS series, confirmed from the pages. Where the index has no dates, take versions from it and dates from the pages.
- Each original page gets one small slice (under 150 tokens is our target). Put it first in that page's outline.
- For the index page, return one combined slice: both series, both dates, both official URLs.
- A5-07: extract the sentence containing "main conference" and an accepted count from each PDF.
- If only one of the two items is found, return a `partial` warning and keep searching. Do not guess.

The code passed five tests on invented data only. Check the real index pages: rows may split version and date across lines or cells.

## Step 5: Verify
1. Save the real pages as fixtures.
2. For each task, list the two expected values with their source lines for my approval, then test for them.
3. Test that the `/find` order matches rule 5 and that changing the "as of" date changes the result.
4. Run the earlier category tests, then ask me to run the official practice benchmark.

## version_select.py
```python
"""Two newest stable release series as of a date, and official-source ordering."""
import re
from datetime import date, datetime
from urllib.parse import urlparse

MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
DATE = re.compile(rf"\d{{4}}-\d{{2}}-\d{{2}}|\b(?:{MONTHS})[a-z]*\.? \d{{1,2}}, \d{{4}}|\b\d{{1,2}} (?:{MONTHS})[a-z]* \d{{4}}")
VERSION = re.compile(r"(?<![\d.\-])(\d+)\.(\d+)(?:\.(\d+))?(-?(?:rc|preview|beta|alpha|a|b)\.?\d*)?(?![\d\-])", re.I)

def parse_date(text):
    if "-" in text:
        return date.fromisoformat(text)
    m, d, y = None, None, None
    for tok in re.findall(r"[A-Za-z]+|\d+", text):
        if tok.isalpha():
            m = datetime.strptime(tok[:3], "%b").month
        elif len(tok) == 4:
            y = int(tok)
        else:
            d = int(tok)
    return date(y, m, d)

def releases(lines):
    """(major, minor, patch, prerelease, date) from index lines holding a version and a date."""
    for line in lines:
        d = DATE.search(line)
        if not d:
            continue
        v = VERSION.search(DATE.sub(" ", line).replace("go", " "))
        if v:
            yield int(v[1]), int(v[2]), int(v[3] or 0), bool(v[4]), parse_date(d[0])

def two_newest_series(lines, as_of=None, major=None, keep=None):
    """Original (x.y.0) releases only; newest series first."""
    first = {}
    for ma, mi, patch, pre, day in releases(lines):
        if pre or patch or (major is not None and ma != major):
            continue
        if (as_of and day > as_of) or (keep and not keep(ma, mi)):
            continue
        first[(ma, mi)] = day
    return [(f"{ma}.{mi}", first[(ma, mi)]) for ma, mi in sorted(first, reverse=True)[:2]]

def source_rank(url, official_hosts):
    """Lower is better: canonical page, then other pages on official hosts, then everything else."""
    p = urlparse(url)
    host = p.netloc.lower().removeprefix("www.")
    if host not in official_hosts:
        return 2
    return 1 if re.search(r"/(draft|dev|latest)/|/(?!en/)[a-z]{2}/\d", p.path) else 0
```
