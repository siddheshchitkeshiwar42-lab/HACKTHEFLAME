"""Offline unit tests for multihop.py."""

from app.retrieval.multihop import (
    Chunk,
    MultiHopHit,
    Slot,
    chunk_html,
    decompose_slots,
    extract_bridge_entity,
    find_multihop_hits,
    is_multihop_query,
    retrieve,
    slot_query_for_page,
)
from app.search.provider import RawSearchHit
from app.services import pipeline

PAGES = {
    "river": (
        "River",
        '<table class="infobox"><tr><th>Named for</th><td>Ada Example</td></tr></table><p>A long river.</p>',
    ),
    "Ada Example": (
        "Ada Example",
        '<table class="infobox"><tr><th>Born</th><td>20 May 1776</td></tr></table><p>An explorer.</p>',
    ),
    "college": (
        "College",
        "<p>The college is a school.</p><h2>History</h2><p>It was founded in 1636.</p>",
    ),
}


def fetch(q: str):
    for key, (title, html) in PAGES.items():
        if key.lower() in q.lower():
            yield "https://example.org/" + title.replace(" ", "_"), title, html


def test_infobox_survives() -> None:
    assert any(
        c.text == "Born: 20 May 1776"
        for c in chunk_html(PAGES["Ada Example"][1], "u", "Ada Example")
    )


def test_every_hop_returned_even_on_tiny_budget() -> None:
    slots = [
        Slot("h1", "longest river namesake", ["named for"]),
        Slot("h2", "{h1} born", ["born"], "date", ["h1"]),
        Slot("h3", "college founded", ["founded"], "date"),
    ]
    r = retrieve(slots, resolve=lambda s, c: "Ada Example", fetch=fetch, budget=10)
    assert "1776" in r["evidence"] and "1636" in r["evidence"] and r["missing"] == []


def test_invented_bridge_rejected() -> None:
    slots = [
        Slot("h1", "longest river namesake", ["named for"]),
        Slot("h2", "{h1} born", ["born"], "date", ["h1"]),
    ]
    r = retrieve(slots, resolve=lambda s, c: "Nobody", fetch=fetch)
    assert r["missing"] == ["h2"] and r["evidence_status"] == "insufficient"


def test_is_multihop_query_and_decompose() -> None:
    q = "How many years separate the founder of Alpha Academy and the opening of Beta Museum?"
    assert is_multihop_query(q)
    slots = decompose_slots(q)
    assert len(slots) >= 2
    assert not is_multihop_query("What is HTTP status 404?")


def test_extract_bridge_entity_from_real_text_only() -> None:
    chunks = [
        Chunk(
            url="https://example.org/Tower",
            title="Tower",
            heading="Lead",
            text="The Tower was named after Ada Example in 1889.",
        )
    ]
    assert extract_bridge_entity(chunks) == "Ada Example"


def test_find_multihop_hits_follows_bridge() -> None:
    mh_pages = {
        "Alpha Tower": (
            "Alpha Tower",
            "<p>Alpha Tower is named after Ada Example and opened in 1889.</p>",
        ),
        "Ada Example": (
            "Ada Example",
            "<p>Ada Example was born in 1776 in London.</p>",
        ),
        "Beta Museum": (
            "Beta Museum",
            "<p>Beta Museum opened in 1986.</p>",
        ),
    }

    def mh_fetch(q: str):
        for key, (title, html) in mh_pages.items():
            if key.lower() in q.lower():
                yield "https://en.wikipedia.org/wiki/" + title.replace(" ", "_"), title, html

    hits = find_multihop_hits(
        "Alpha Tower named after and the opening of Beta Museum",
        fetch=mh_fetch,
        max_slots=3,
    )
    urls = [h.url for h in hits]
    assert "https://en.wikipedia.org/wiki/Alpha_Tower" in urls
    assert "https://en.wikipedia.org/wiki/Beta_Museum" in urls
    assert "https://en.wikipedia.org/wiki/Ada_Example" in urls
    assert all(len(h.why) <= 300 for h in hits)


def test_slot_query_for_page_narrows_to_matching_slot() -> None:
    full = "How many years separate the founding of Alpha College and the opening of Beta Museum?"
    narrowed = slot_query_for_page(full, "Beta Museum — Wikipedia", "https://en.wikipedia.org/wiki/Beta_Museum")
    assert "beta museum" in narrowed.lower()
    assert "alpha college" not in narrowed.lower()


def test_find_pages_prepends_multihop_hits(monkeypatch) -> None:
    monkeypatch.setattr(
        pipeline,
        "search_web",
        lambda **_kwargs: (
            "tavily",
            [
                RawSearchHit(
                    title="Generic Result",
                    url="https://example.com/generic",
                    snippet="Some snippet",
                    published_date=None,
                    trust_score=0.7,
                    why_it_fits="Matched example.com",
                )
            ],
        ),
    )
    monkeypatch.setattr(
        pipeline,
        "find_multihop_hits",
        lambda _q, max_slots=3: [
            MultiHopHit(
                slot_id="s1",
                url="https://en.wikipedia.org/wiki/Alpha_Tower",
                title="Alpha Tower — Wikipedia",
                snippet="Opened in 1889.",
                why="[s1] Alpha Tower: Opened in 1889.",
                query="Alpha Tower",
            ),
            MultiHopHit(
                slot_id="s2",
                url="https://en.wikipedia.org/wiki/Beta_Museum",
                title="Beta Museum — Wikipedia",
                snippet="Opened in 1986.",
                why="[s2] Beta Museum: Opened in 1986.",
                query="Beta Museum",
            ),
        ],
    )
    res = pipeline.find_pages(
        query="How many years separate Alpha Tower and the opening of Beta Museum?"
    )
    assert res.results[0].url == "https://en.wikipedia.org/wiki/Alpha_Tower"
    assert res.results[1].url == "https://en.wikipedia.org/wiki/Beta_Museum"
    assert res.results[2].url == "https://example.com/generic"
    assert len(res.results[0].why) <= 300

