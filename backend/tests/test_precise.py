"""Offline unit tests for precise.py."""

from app.retrieval.precise import allowed, best, chunk_page

BALANCE = """<h2>Balance Sheet</h2><p>In millions.</p><table>
<tr><td></td><td>2023</td><td>2022</td></tr>
<tr><td>Assets:</td></tr>
<tr><td>Cash</td><td>$</td><td>111</td><td>222</td></tr>
<tr><td>Deferred taxes</td><td>333</td><td>444</td></tr></table>"""


def test_row_keeps_year_columns_and_alias_matches() -> None:
    r = best(
        "deferred tax assets 2023",
        chunk_page(BALANCE, "u", "Co"),
        labels=["Deferred taxes"],
    )
    assert "2023=333; 2022=444" in r["evidence"] and "111" not in r["evidence"]


def test_medal_row_only() -> None:
    html = """<table><tr><th>Nation</th><th>Gold</th><th>Bronze</th></tr>
    <tr><td>Aland</td><td>1</td><td>2</td></tr><tr><td>Borduria</td><td>3</td><td>4</td></tr></table>"""
    r = best("bronze medals", chunk_page(html, "u", "Games"), require=["Borduria"])
    assert "Bronze=4" in r["evidence"] and "Aland" not in r["evidence"]


def test_rfc_pre_text_is_read() -> None:
    html = "<pre>4.2.2.  Calculating Heuristic Freshness\n\n   A cache may assign an example lifetime here.</pre>"
    assert (
        "example lifetime"
        in best("heuristic example lifetime", chunk_page(html, "u", "RFC"))["evidence"]
    )


def test_source_allowlist() -> None:
    assert allowed("https://www.rfc-editor.org/rfc/rfc9113.html", "http_spec")
    assert not allowed("https://example.com/http2", "http_spec")
    assert not allowed("https://notsec.gov/x", "us_filing")


def test_budget_reports_insufficient() -> None:
    assert (
        best("cash", chunk_page(BALANCE, "u", "Co"), max_tokens=1)["evidence_status"]
        == "insufficient"
    )

