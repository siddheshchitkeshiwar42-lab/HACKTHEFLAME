"""Offline unit tests for multihop.py."""

from app.retrieval.multihop import Slot, chunk_html, retrieve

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

