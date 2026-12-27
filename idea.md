# AgentSeek: complete fix for the failing tests

**Instructions for the coding agent:** do Part A, then Part B. Run all tests after each change. Never hard-code a test question, page or answer into the engine. Report real results only.

## Part A: single-fact tests (A1-xx, "The whole page comes back")

### A1. What each failure means
| Grader message | Tests | Fix |
|---|---|---|
| Fact missing | 12, 17, 19, 22, 23, 24, 25 | right source, keep tables and `<pre>`, know other names for the fact |
| Too large a share of the source | 18, 20 | return only the answering row or passage; no padding |
| Not an accepted source | 26 | allow only primary sources for that task type |

### A2. Route by question type (`find`)
| Type | Fetch first | Notes |
|---|---|---|
| HTTP behaviour | RFC 9110 (semantics), 9111 (caching), 9113 (HTTP/2) at `https://www.rfc-editor.org/rfc/rfcNNNN.html` | Use current RFCs, not blogs or obsolete ones (7234, 7540). Split by section number. |
| US company filing | the 10-K or annual report on `sec.gov` | See A3. |
| Census | census.gov / statcan.gc.ca tables | Match the census year exactly. |
| Sports | the official or Wikipedia page for that one event | Medal table row, or the team's statistics row. |

The accepted-source list of the grader is unknown. If a fact is right but the source is rejected, change the source order for that **type**.

### A3. Company filings
1. Find the CIK in `https://www.sec.gov/files/company_tickers.json`.
2. Use `https://data.sec.gov/api/xbrl/companyconcept/CIK##########/us-gaap/AssetsCurrent.json` to locate the value and filing. No API key; send a `User-Agent` with your name and email.
3. Pick the fact by its `end` date and `form` = `10-K`. `fy` describes the filing, so it can point to a prior-year number.
4. Return the matching row **from the filing page itself**, with its column years and the unit ("In millions"). The grader may not accept the JSON link.
5. Companies label rows differently. Pass other wordings as `labels`, for example "deferred tax assets" -> `["Deferred taxes", "Deferred income taxes"]`. Check you are on the balance sheet, not only the tax footnote.
6. Some annual reports are a separate exhibit (EX-13) or PDF. If the row is not in the main 10-K, search the filing's other documents.

### A4. Return less
- Return one row or one passage with its header, source URL and unit. Start with `max_tokens=300`.
- The grader's "share of source" limit is unknown. Lower the cap (300, 200, 120) until tests 18 and 20 pass, then recheck every solved test, including A1-16 and A1-21.
- Never add the intro, neighbouring rows or a second source "just in case".
- For totals that no page states (goals over a tournament), use `top=7` to return the team's match results, so the calling model can add them.

### A5. `backend/app/retrieval/precise.py`
Needs `multihop.py` from Part B in the same folder.

```python
"""Single-fact retrieval: trusted source, table-aware chunks, smallest answer."""
import re
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from .multihop import Chunk, bm25, chunk_html, tokens

SOURCES = {  # task type -> hosts allowed to support the answer
    "http_spec": ["rfc-editor.org", "httpwg.org"],
    "us_filing": ["sec.gov"],           # add the company's investor-relations host
    "ca_census": ["statcan.gc.ca", "wikipedia.org"],
    "us_census": ["census.gov", "wikipedia.org"],
    "sports":    ["olympics.com", "fifa.com", "wikipedia.org"],
}


def allowed(url, kind):
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in SOURCES.get(kind, []))


def txt(n):
    return re.sub(r"\s+", " ", n.get_text(" ", strip=True)).strip()


def table_rows(soup, url, title):
    """One chunk per data row, each carrying caption, column names and row label."""
    out = []
    for t in soup.find_all("table"):
        if "infobox" in t.get("class", []) or t.find("table"):
            continue
        cap = txt(t.caption) if t.caption else ""
        prev = t.find_previous(["h1", "h2", "h3", "h4", "p"])
        context = cap or (txt(prev)[:120] if prev else "Table")
        head, section = [], ""
        for tr in t.find_all("tr"):
            cells = tr.find_all(["th", "td"], recursive=False)
            vals = [txt(c) for c in cells]
            filled = [v for v in vals if v and v != "$"]
            if not filled:
                continue
            years = all(re.fullmatch(r"(19|20)\d\d", v) for v in filled)
            if all(c.name == "th" for c in cells) or years:
                head = filled
                continue
            if len(filled) == 1:            # "Current assets:" style sub-heading
                section = filled[0]
                continue
            label, rest = filled[0], filled[1:]
            names = head[-len(rest):] if len(head) >= len(rest) else []
            pairs = [f"{n}={v}" for n, v in zip(names, rest)] if names else rest
            out.append(Chunk(url, title, context, f"{section} {label}: {'; '.join(pairs)}".strip()))
        t.decompose()
    return out


def chunk_page(html, url, title):
    soup = BeautifulSoup(html, "html.parser")
    for n in soup.select("style,script,sup.reference,.navbox,.reflist"):
        n.decompose()
    pre = [Chunk(url, title, "Text", " ".join(p.split()))     # RFC and plain-text pages
           for block in soup.find_all("pre")
           for p in re.split(r"\n\s*\n", block.get_text()) if len(p.split()) > 5]
    for block in soup.find_all("pre"):
        block.decompose()
    rows = table_rows(soup, url, title)       # removes data tables, keeps infoboxes
    return rows + pre + chunk_html(str(soup), url, title)


def best(query, chunks, labels=(), require=(), max_tokens=300, top=1):
    """labels: other wordings of the fact. require: words that ALL must appear."""
    ok = [c for c in chunks
          if all(r.lower() in f"{c.heading} {c.text}".lower() for r in require)]
    q = f"{query} {' '.join(labels)}"
    scored = [(s + 5 * any(l.lower() in c.text.lower() for l in labels), c)
              for s, c in bm25(q, ok)]
    scored.sort(key=lambda x: -x[0])
    out, used = [], 0
    for s, c in scored:
        line = c.render()
        if s <= 0 or len(out) == top or used + tokens(line) > max_tokens:
            break
        out.append(line)
        used += tokens(line)
    return {"evidence": "\n".join(out), "returned_tokens": used,
            "evidence_status": "sufficient" if out else "insufficient"}
```

### A6. `backend/tests/test_precise.py`
```python
from app.retrieval.precise import allowed, best, chunk_page

BALANCE = """<h2>Balance Sheet</h2><p>In millions.</p><table>
<tr><td></td><td>2023</td><td>2022</td></tr>
<tr><td>Assets:</td></tr>
<tr><td>Cash</td><td>$</td><td>111</td><td>222</td></tr>
<tr><td>Deferred taxes</td><td>333</td><td>444</td></tr></table>"""  # made-up numbers

def test_row_keeps_year_columns_and_alias_matches():
    r = best("deferred tax assets 2023", chunk_page(BALANCE, "u", "Co"), labels=["Deferred taxes"])
    assert "2023=333; 2022=444" in r["evidence"] and "111" not in r["evidence"]

def test_medal_row_only():
    html = """<table><tr><th>Nation</th><th>Gold</th><th>Bronze</th></tr>
    <tr><td>Aland</td><td>1</td><td>2</td></tr><tr><td>Borduria</td><td>3</td><td>4</td></tr></table>"""
    r = best("bronze medals", chunk_page(html, "u", "Games"), require=["Borduria"])
    assert "Bronze=4" in r["evidence"] and "Aland" not in r["evidence"]

def test_rfc_pre_text_is_read():
    html = "<pre>4.2.2.  Calculating Heuristic Freshness\n\n   A cache may assign an example lifetime here.</pre>"
    assert "example lifetime" in best("heuristic example lifetime", chunk_page(html, "u", "RFC"))["evidence"]

def test_source_allowlist():
    assert allowed("https://www.rfc-editor.org/rfc/rfc9113.html", "http_spec")
    assert not allowed("https://example.com/http2", "http_spec")
    assert not allowed("https://notsec.gov/x", "us_filing")

def test_budget_reports_insufficient():
    assert best("cash", chunk_page(BALANCE, "u", "Co"), max_tokens=1)["evidence_status"] == "insufficient"
```

Wire it in: `find` picks the type, fetches allowed pages with your own HTTPX fetcher (send a `User-Agent`, check the status, cache the page), then runs `chunk_page` and `best`. For PDFs, extract text and tables first; this module reads HTML only.

### A7. What to check for each test
These expected facts are from general knowledge and are **not verified against the grader**. Confirm each at the source. Use them only in evaluation.

| Test | Query hints | Expected fact |
|---|---|---|
| 12 | Intel, "Total current assets", 2022 column | about $50,407 million |
| 17 | IBM, "Deferred taxes", 2023 balance sheet | about $6,656 million |
| 18 | Saskatchewan, 2016 census, population % change | 1,098,352; up about 6.3% |
| 19 | Michigan, 2010 census, population | 9,883,640 |
| 20 | 1992 medal table, France row | 16 bronze |
| 22 | Croatia, 2018, goals for | 14 |
| 23 | Morocco, 2022, goals against | 5 |
| 24 | RFC 9110 sections 7.7 and 8.8; RFC 9111 section 4.3 | read the task text to choose the passage |
| 25 | RFC 9111 section 4.2.2 | the heuristic example (a 10% fraction) |
| 26 | RFC 9113 sections 4.2 and 6.5.2 | frame size 16,384 (initial) to 16,777,215 (maximum) |

### A8. If a test still fails
Log these for that test and fix the first stage that is wrong: URL chosen, HTTP status, is the fact in the raw HTML, is it in a chunk, was it ranked first, was it cut by the cap.

## Part B: multi-page tests (H-MH-xx)
### B0. The problem
Failing tests H-MH-02, 04, 07, 08, 09, 10, 11, 12, 13 all report: *"The text your engine returned didn't hold a fact the task asks for."* They returned 2,624–6,506 tokens. So the first target is **recall** (every needed fact present). Reduce tokens only after that.

Likely causes (inferred from the screenshot and README; the engine code was not reviewed):
1. One search for the whole question, so the second or third page is never fetched.
2. The second search needs a name that is only found on the first page (bridge entity).
3. Infobox and table values (born, opened, launched) are lost in text extraction.
4. One global top-k lets one page take all the space.
5. Sentences lose their subject after chunking ("He designed it in ...").

### B1. Diagnose first (30 minutes)
For each failed test, save the text after every stage and find where the fact disappears:

| Stage | Fact missing here means | Fix |
|---|---|---|
| search results | wrong or too-broad query | per-slot queries (step 2) |
| raw HTML | wrong page or failed fetch | fetch next result, check status |
| extracted text | extractor dropped it | infobox/table extraction (step 3) |
| ranked chunks | ranking | entity + keyword gate |
| final output | budget cut it | reserve space per slot |

### B2. Plan the question as slots
The calling agent or a small LLM call turns the question into slots, in dependency order. Planner prompt:

```text
Break the question into the smallest facts needed to answer it. Return only JSON:
[{"id":"h1","query":"...","must":["..."],"kind":"date|number|text","depends_on":[]}]
Rules: one fact per slot. One slot per person/item in a group ("three laureates" = 3 slots
per fact needed). If a name is not in the question, make a slot that finds it and write
{h1} where later queries need it. Do not answer the question.
```

`must` lists words that the evidence should contain, with synonyms (`["born","birth"]`).

Bridge resolver prompt (only for slots that others depend on):

```text
From the passages only, give the shortest exact string that answers: <query>.
Copy it verbatim. If it is not there, reply NONE.
```

If you can't use an LLM, let the calling agent run the hops: call `find`/`open` once per slot.

### B3. Core module: `backend/app/retrieval/multihop.py`
Needs `httpx`, `beautifulsoup4`, `tiktoken`. It uses the Wikipedia API; add your existing Tavily/Exa search as a second `fetch` function for non-Wikipedia facts.

```python
"""Multi-hop retrieval: one evidence slot per fact, never one global top-k."""
import math, re
from collections import Counter
from dataclasses import dataclass, field
import httpx
from bs4 import BeautifulSoup

UA = {"User-Agent": "AgentSeek/0.1 (contact: YOUR-EMAIL)"}  # set a real contact
API = "https://en.wikipedia.org/w/api.php"
STOP = set("the a an of in on at to and or was is were did for by with when who what which how".split())


@dataclass
class Slot:
    id: str
    query: str                      # may contain {h1}: filled from an earlier slot
    must: list = field(default_factory=list)   # ANY of these words must appear
    kind: str = "text"              # "date" | "number" | "text"
    depends_on: list = field(default_factory=list)


@dataclass
class Chunk:
    url: str
    title: str
    heading: str
    text: str

    def render(self):
        return f"[{self.title} > {self.heading}] {self.text} ({self.url})"


def tokens(s):
    try:
        import tiktoken
        return len(tiktoken.get_encoding("cl100k_base").encode(s))
    except Exception:
        return len(s) // 4 + 1


def words(s):
    return [w for w in re.findall(r"\w+", s.lower()) if w not in STOP]


def clean(node):
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def chunk_html(html, url, title, size=90):
    """Keep infobox rows, tables, lists and lead. Every chunk carries its page title."""
    soup = BeautifulSoup(html, "html.parser")
    for n in soup.select("style,script,sup.reference,.navbox,.reflist,.mw-editsection"):
        n.decompose()
    out = []
    for box in soup.select("table.infobox"):
        section = ""
        for tr in box.find_all("tr"):
            th, td = tr.find("th", recursive=False), tr.find("td", recursive=False)
            if th and td:
                label = f"{section} {clean(th)}".strip()
                out.append(Chunk(url, title, "Infobox", f"{label}: {clean(td)}"))
            elif th:
                section = clean(th)
        box.decompose()
    heading, buf = "Lead", []

    def flush():
        if buf:
            out.append(Chunk(url, title, heading, " ".join(buf)))
            buf.clear()

    for el in soup.find_all(["h2", "h3", "p", "li", "tr", "figcaption"]):
        if el.name in ("h2", "h3"):
            flush()
            heading = clean(el)
            continue
        if el.name != "tr" and el.find_parent("table"):
            continue
        text = " | ".join(clean(c) for c in el.find_all(["th", "td"])) if el.name == "tr" else clean(el)
        if not text:
            continue
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
            if buf and len(" ".join(buf + [sent]).split()) > size:
                flush()
            buf.append(sent)
        flush()
    return out


def bm25(query, chunks, k1=1.5, b=0.75):
    docs = [words(f"{c.title} {c.heading} {c.text}") for c in chunks]
    if not docs:
        return []
    avg = sum(map(len, docs)) / len(docs) or 1
    df = Counter(w for d in docs for w in set(d))
    scored = []
    for c, d in zip(chunks, docs):
        tf = Counter(d)
        s = sum(math.log(1 + (len(docs) - df[w] + .5) / (df[w] + .5)) * tf[w] * (k1 + 1)
                / (tf[w] + k1 * (1 - b + b * len(d) / avg))
                for w in set(words(query)) if tf[w])
        scored.append((s, c))
    return sorted(scored, key=lambda x: -x[0])


def satisfies(slot, chunk):
    """Cheap gate: does this chunk look like it holds the needed fact?"""
    hay = f"{chunk.heading} {chunk.text}".lower()
    if slot.must and not any(m.lower() in hay for m in slot.must):
        return False
    if slot.kind == "date":
        return bool(re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", chunk.text))
    if slot.kind == "number":
        return bool(re.search(r"\d", chunk.text))
    return True


def wiki_pages(query, n=3):
    with httpx.Client(headers=UA, timeout=20) as cx:
        r = cx.get(API, params={"action": "query", "list": "search", "srsearch": query,
                                "srlimit": n, "format": "json"})
        r.raise_for_status()
        for hit in r.json()["query"]["search"]:
            p = cx.get(API, params={"action": "parse", "page": hit["title"], "prop": "text",
                                    "redirects": 1, "format": "json", "formatversion": 2})
            p.raise_for_status()
            url = "https://en.wikipedia.org/wiki/" + hit["title"].replace(" ", "_")
            yield url, hit["title"], p.json()["parse"]["text"]


def gather(slot, fetch=wiki_pages, keep=3):
    """Read pages one at a time; stop as soon as the slot is satisfied."""
    pool, good = [], []
    for url, title, html in fetch(slot.query):
        from .precise import chunk_page      # local import avoids a cycle
        pool += chunk_page(html, url, title)
        good = [c for s, c in bm25(f"{slot.query} {' '.join(slot.must)}", pool)
                if s > 0 and satisfies(slot, c)]
        if good:
            break
    return good[:keep]


def pack(found, budget):
    """Round 1 gives every slot its best chunk; later rounds spend what is left."""
    out, seen, used = [], set(), 0
    for rank in range(3):
        for sid, chunks in found.items():
            if rank >= len(chunks):
                continue
            line = chunks[rank].render()
            cost = tokens(line)
            if line in seen or (rank > 0 and used + cost > budget):
                continue
            seen.add(line)
            used += cost
            out.append(f"{sid}: {line}")
    return "\n".join(out), used


def retrieve(slots, resolve=None, fetch=wiki_pages, budget=1200):
    """resolve(slot, chunks) -> the bridge value as a string (LLM or infobox lookup)."""
    found, values, missing = {}, {}, []
    needed = {d for s in slots for d in s.depends_on}
    for s in slots:                                   # slots are listed in dependency order
        if any(d not in values for d in s.depends_on):
            missing.append(s.id)
            continue
        s.query = s.query.format(**values)
        s.must = [m.format(**values) for m in s.must]
        chunks = gather(s, fetch)
        if not chunks:
            missing.append(s.id)
            continue
        found[s.id] = chunks
        if s.id in needed and resolve:
            v = resolve(s, chunks)
            if v and any(v.lower() in c.text.lower() for c in chunks):  # no invented bridges
                values[s.id] = v
    text, used = pack(found, budget)
    return {"evidence": text, "returned_tokens": used, "missing": missing,
            "evidence_status": "insufficient" if missing else "sufficient"}
```

### B4. Offline tests: `backend/tests/test_multihop.py`

```python
from app.retrieval.multihop import Slot, chunk_html, retrieve

PAGES = {  # synthetic fixtures, no network
 "river": ("River", '<table class="infobox"><tr><th>Named for</th><td>Ada Example</td></tr></table><p>A long river.</p>'),
 "Ada Example": ("Ada Example", '<table class="infobox"><tr><th>Born</th><td>20 May 1776</td></tr></table><p>An explorer.</p>'),
 "college": ("College", '<p>The college is a school.</p><h2>History</h2><p>It was founded in 1636.</p>'),
}
def fetch(q):
    for key,(title,html) in PAGES.items():
        if key.lower() in q.lower():
            yield "https://example.org/"+title.replace(" ","_"), title, html

def test_infobox_survives():
    assert any(c.text == "Born: 20 May 1776" for c in chunk_html(PAGES["Ada Example"][1], "u", "Ada Example"))

def test_every_hop_returned_even_on_tiny_budget():
    slots=[Slot("h1","longest river namesake",["named for"]),
           Slot("h2","{h1} born",["born"],"date",["h1"]),
           Slot("h3","college founded",["founded"],"date")]
    r=retrieve(slots, resolve=lambda s,c:"Ada Example", fetch=fetch, budget=10)
    assert "1776" in r["evidence"] and "1636" in r["evidence"] and r["missing"]==[]

def test_invented_bridge_rejected():
    slots=[Slot("h1","longest river namesake",["named for"]), Slot("h2","{h1} born",["born"],"date",["h1"])]
    r=retrieve(slots, resolve=lambda s,c:"Nobody", fetch=fetch)
    assert r["missing"]==["h2"] and r["evidence_status"]=="insufficient"
```

### B5. Wire it in
- Add `POST /api/answer-evidence` taking `question`, `slots` (optional) and `max_tokens`. Run the planner if `slots` is empty.
- Expose the same service function as an MCP tool. Tool description: *"For questions needing facts from several pages. Returns one cited passage per required fact and lists any missing fact."*
- If your test harness calls only `find`, call this pipeline from inside `find`.
- Run slots with no dependency in parallel (`asyncio.gather`) and cache pages in SQLite.

### B6. Escalate when a slot is missing
Try in this order, only for the missing slot:
1. Shorter query: just the entity name.
2. Synonyms in `must` (opened / completed / dedicated; founded / established).
3. Next 3 search results.
4. Second search provider.
5. Return `insufficient` with the slot ID. Never fill it from model memory.

### B7. Check the 9 tests
These are **guesses from the titles**, from general knowledge. Compare with the real task text. Use them only in evaluation scripts.

| Test | Facts the returned text probably needs |
|---|---|
| 02 | BC's longest river (Fraser); namesake Simon Fraser born 1776; Harvard founded 1636 |
| 04 | Gustave Eiffel and his role in the Statue of Liberty; the statue fact asked for (e.g. dedicated 1886) |
| 07 | Chandra is named for Subrahmanyan Chandrasekhar; Spitzer launched 2003; the namesake fact asked for |
| 08 | I. M. Pei designed the Pyramid; Musée d'Orsay opened 1986 |
| 09 | John A. Roebling designed the Brooklyn Bridge; Golden Gate Bridge opened 1937 |
| 10 | Marie Curie (Chemistry 1911); Irène Joliot-Curie and Frédéric Joliot (Chemistry 1935) |
| 11 | Fleming, Chain and Florey (1945), one slot each for each one's contribution |
| 12 | Henry Dunant; International Committee of the Red Cross Peace Prizes (1917, 1944, 1963) |
| 13 | Shockley, Bardeen, Brattain (1956); Bardeen's superconductivity prize (1972) |

### B8. Cut tokens after tests pass
- Start with `budget=1200`. Lower it (900, 700, 500) and keep the lowest value where **every** test still passes.
- Return infobox rows instead of paragraphs when they answer the slot.
- Remove duplicate chunks. Never drop a slot's only chunk to meet the budget.
- Also write 10 new multi-hop questions you have not tuned on. They show whether the fix is general.

### B9. Done when
- [ ] Offline tests pass.
- [ ] Each of the 9 tests returns every required fact, with a source URL.
- [ ] Unseen questions are measured too.
- [ ] Average returned tokens is reported next to pass rate.

## Sources
- SEC data APIs: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- SEC access rules (User-Agent): https://www.sec.gov/edgar/searchedgar/accessing-edgar-data.htm
- HTTP caching, RFC 9111: https://www.rfc-editor.org/rfc/rfc9111.txt
- IRCoT: https://arxiv.org/pdf/2212.10509.pdf