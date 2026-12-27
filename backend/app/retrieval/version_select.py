"""Two newest stable release series as of a date, and official-source ordering."""

from __future__ import annotations

import re
from datetime import date, datetime
from urllib.parse import urlparse

from bs4 import BeautifulSoup

MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
DATE = re.compile(
    rf"\d{{4}}-\d{{2}}-\d{{2}}|\b(?:{MONTHS})[a-z]*\.?\s+\d{{1,2}},\s+\d{{4}}|\b\d{{1,2}}\s+(?:{MONTHS})[a-z]*\s+\d{{4}}",
    re.I,
)
AS_OF_RE = re.compile(
    rf"\bas\s+of\s+(\d{{4}}-\d{{2}}-\d{{2}}|(?:{MONTHS})[a-z]*\.?\s+\d{{1,2}},\s+\d{{4}}|\d{{1,2}}\s+(?:{MONTHS})[a-z]*\s+\d{{4}})",
    re.I,
)
VERSION = re.compile(
    r"(?<![\d.\-])(\d+)\.(\d+)(?:\.(\d+))?(-?(?:rc|preview|beta|alpha|a|b)\.?\d*)?(?![\d\-])",
    re.I,
)


def parse_date(text: str) -> date:
    clean = text.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", clean):
        return date.fromisoformat(clean)
    m = d = y = None
    for tok in re.findall(r"[A-Za-z]+|\d+", clean):
        if tok.isalpha():
            m = datetime.strptime(tok[:3], "%b").month
        elif len(tok) == 4:
            y = int(tok)
        else:
            d = int(tok)
    if m is None or d is None or y is None:
        raise ValueError(f"Unparseable date: {text!r}")
    return date(y, m, d)


def parse_as_of_date(query: str) -> date | None:
    """Extract an 'As of <date>' cutoff from a query string if present."""
    m = AS_OF_RE.search(query)
    if not m:
        return None
    try:
        return parse_date(m.group(1))
    except ValueError:
        return None


def releases(lines):
    """Yield (major, minor, patch, prerelease, date) from index lines holding a version and a date."""
    for line in lines:
        d = DATE.search(line)
        if not d:
            continue
        cleaned = re.sub(r"\bgo(?=\d)", " ", DATE.sub(" ", line), flags=re.I)
        v = VERSION.search(cleaned)
        if not v:
            continue
        try:
            day = parse_date(d.group(0))
        except ValueError:
            continue
        yield int(v.group(1)), int(v.group(2)), int(v.group(3) or 0), bool(v.group(4)), day


def two_newest_series(lines, as_of: date | None = None, major: int | None = None, keep=None):
    """Original (x.y.0) stable releases only; newest series first."""
    first: dict[tuple[int, int], date] = {}
    for ma, mi, patch, pre, day in releases(lines):
        if pre or patch or (major is not None and ma != major):
            continue
        if (as_of and day > as_of) or (keep and not keep(ma, mi)):
            continue
        key = (ma, mi)
        if key not in first or day < first[key]:
            first[key] = day
    return [(f"{ma}.{mi}", first[(ma, mi)]) for ma, mi in sorted(first, reverse=True)[:2]]


def source_rank(url: str, official_hosts: set[str] | tuple[str, ...]) -> int:
    """Lower is better: canonical official page (0), draft/dev/translation (1), everything else (2)."""
    p = urlparse(url)
    host = p.netloc.lower().removeprefix("www.")
    if host not in official_hosts:
        return 2
    return 1 if re.search(r"/(draft|dev|latest)/|/(?!en/)[a-z]{2}/\d", p.path) else 0


def release_index_slice(html: str, query: str) -> str | None:
    """Build a compact slice listing the two newest original (x.y.0) releases as of query cutoff."""
    soup = BeautifulSoup(html, "html.parser")
    for x in soup.select("script, style, nav, footer, noscript"):
        x.decompose()
    lines: list[str] = []
    for tr in soup.find_all("tr"):
        txt = " ".join(tr.get_text(" ", strip=True).split())
        if txt:
            lines.append(txt)
    for el in soup.find_all(["h1", "h2", "h3", "li", "p"]):
        txt = " ".join(el.get_text(" ", strip=True).split())
        if txt and len(txt) <= 220:
            lines.append(txt)

    as_of = parse_as_of_date(query)
    # Detect explicit major series filter (e.g. "Ruby 3.x", "SQLite 3.x")
    major_match = re.search(r"\b(\d+)\.x\b", query, re.I)
    major = int(major_match.group(1)) if major_match else None

    picked = two_newest_series(lines, as_of=as_of, major=major)
    if not picked:
        # Fallback for undated release indexes (e.g. Django lists "X.Y release notes" without dates)
        undated: list[tuple[int, int]] = []
        for a in soup.find_all("a", href=True):
            href = str(a["href"])
            m = re.search(r"/releases/(\d+)\.(\d+)/?$", href) or re.match(
                r"^(?:Django\s+)?(\d+)\.(\d+)\s+release\s+notes$",
                " ".join(a.get_text(" ", strip=True).split()),
                re.I,
            )
            if m:
                ver = (int(m.group(1)), int(m.group(2)))
                if (major is None or ver[0] == major) and ver not in undated:
                    undated.append(ver)
        if not undated:
            return None
        top_undated = sorted(undated, reverse=True)[:4]
        title = soup.title.get_text(" ", strip=True) if soup.title else "Release History"
        header = f"## {title} (undated index; verify release dates on individual notes)"
        return "\n".join([header, *(f"- {ma}.{mi} release notes" for ma, mi in top_undated)])

    title = soup.title.get_text(" ", strip=True) if soup.title else "Release History"
    header = f"## {title}" + (f" (as of {as_of.isoformat()})" if as_of else "")
    body = [f"- {ver}.0 — {day.isoformat()}" for ver, day in picked]
    return "\n".join([header, *body])

