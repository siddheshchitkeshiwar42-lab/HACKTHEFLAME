"""Unit tests for minimal_slice.py table and prose extraction."""

from app.retrieval.minimal_slice import html_prose_slice, prose_slice, table_slice


def test_table_slice_handles_split_dollar_and_footnotes() -> None:
    html = """
    <h2>Consolidated Balance Sheets</h2>
    <p>(Dollars in millions)</p>
    <table>
      <tr><th></th><th colspan="2">Dec 31, 2023</th><th colspan="2">Dec 31, 2022</th></tr>
      <tr><td>Current assets:</td><td></td><td></td><td></td><td></td></tr>
      <tr><td>Cash and cash equivalents<sup>1</sup></td><td>$</td><td>10,000</td><td>$</td><td>8,500</td></tr>
      <tr><td>Total current assets</td><td>$</td><td>25,000</td><td>$</td><td>22,000</td></tr>
      <tr><td>Goodwill</td><td>$</td><td>12,345</td><td>$</td><td>11,000</td></tr>
    </table>
    """
    out = table_slice(html, "What was total current assets as of Dec 31, 2023?")
    assert out is not None
    assert "Consolidated Balance Sheets" in out
    assert "in millions" in out.lower()
    assert "Dec 31, 2023" in out
    assert "Total current assets | 25,000 | 22,000" in out
    assert "Goodwill" not in out


def test_table_slice_prefers_overall_over_reallocation_table() -> None:
    html = """
    <h2>Reallocation medal table</h2>
    <table>
      <tr><th>Nation</th><th>Gold</th><th>Silver</th><th>Bronze</th><th>Total</th></tr>
      <tr><td>Ukraine</td><td>0</td><td>0</td><td>1</td><td>1</td></tr>
    </table>
    <h2>Overall medal table</h2>
    <table>
      <tr><th>Nation</th><th>Gold</th><th>Silver</th><th>Bronze</th><th>Total</th></tr>
      <tr><td>United States</td><td>37</td><td>24</td><td>32</td><td>93</td></tr>
      <tr><td>Ukraine</td><td>3</td><td>10</td><td>10</td><td>23</td></tr>
      <tr><td>France</td><td>13</td><td>14</td><td>11</td><td>38</td></tr>
    </table>
    """
    out = table_slice(html, "Ukraine total medals, use the overall medal table, not the reallocation table")
    assert out is not None
    assert "Overall medal table" in out
    assert "Ukraine | 3 | 10 | 10 | 23" in out
    assert "United States" not in out


def test_table_slice_handles_world_cup_standings_unseen_variant() -> None:
    html = """
    <h3>Final standings</h3>
    <table>
      <tr><th>Pos</th><th>Team</th><th>Pld</th><th>GF</th><th>GA</th></tr>
      <tr><td>1</td><td>Argentina</td><td>7</td><td>15</td><td>8</td></tr>
      <tr><td>2</td><td>France</td><td>7</td><td>16</td><td>8</td></tr>
      <tr><td>4</td><td>Morocco</td><td>7</td><td>6</td><td>5</td></tr>
    </table>
    """
    out = table_slice(html, "In the final standings table, what is Morocco's Goals Against (GA)?")
    assert out is not None
    assert "GF" in out and "GA" in out
    assert "Morocco | 7 | 6 | 5" in out
    assert "Argentina" not in out


def test_prose_slice_returns_matching_paragraphs_in_order() -> None:
    paragraphs = [
        "Introduction discussing general HTTP protocol history and versioning.",
        "The initial value for SETTINGS_MAX_FRAME_SIZE is 2^14 (16,384) octets.",
        "Unrelated text about connection preface framing and server push rules.",
        "A receiver MUST treat a value outside 16,384 to 16,777,215 octets as a connection error of type PROTOCOL_ERROR.",
    ]
    out = prose_slice(paragraphs, "SETTINGS_MAX_FRAME_SIZE initial value and connection error type")
    assert out is not None
    assert "16,384" in out
    assert "PROTOCOL_ERROR" in out
    assert "Unrelated text" not in out
    assert out.index("16,384") < out.index("PROTOCOL_ERROR")


def test_html_prose_slice_strips_nav_and_keeps_rule() -> None:
    html = """
    <html><body>
      <nav>Home | Docs | About</nav>
      <h2>Heuristic Freshness</h2>
      <p>Since origin servers do not always provide explicit expiration times, a cache MAY assign a heuristic expiration time.</p>
      <p>A typical setting is 10% of the time since Last-Modified. A cache MUST NOT use heuristics when a response contains an explicit expiration time.</p>
      <footer>Copyright RFC</footer>
    </body></html>
    """
    out = html_prose_slice(html, "heuristic freshness typical percentage Last-Modified condition")
    assert out is not None
    assert "10%" in out
    assert "MUST NOT" in out
    assert "Home | Docs" not in out

