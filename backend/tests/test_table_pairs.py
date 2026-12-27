"""Unit tests for table_pairs.py colspan-safe column pairing and table selection."""

from app.retrieval.table_pairs import table_pairs


def test_table_pairs_does_not_repeat_colspan_values() -> None:
    html = """
    <h2>Consolidated Balance Sheets</h2>
    <p>(in millions)</p>
    <table>
      <tr><th></th><th colspan="2">Feb 2, 2019</th><th colspan="2">Feb 3, 2018</th></tr>
      <tr><td>Merchandise inventories</td><td>$</td><td>5,409</td><td>$</td><td>5,209</td></tr>
      <tr><td>Total current assets</td><td>$</td><td>8,870</td><td>$</td><td>9,391</td></tr>
    </table>
    """
    out = table_pairs(html, "Give Merchandise inventories and Total current assets as of Feb 2, 2019 and Feb 3, 2018")
    assert out is not None
    assert "Consolidated Balance Sheets" in out
    assert "in millions" in out.lower()
    assert "Merchandise inventories — Feb 2, 2019: 5,409" in out
    assert "Total current assets — Feb 2, 2019: 8,870" in out


def test_table_pairs_prefers_balance_sheet_over_cash_flow() -> None:
    html = """
    <h2>Cash Flows</h2>
    <table>
      <tr><th>Line item</th><th>2023</th><th>2022</th></tr>
      <tr><td>Operating activities</td><td>100</td><td>90</td></tr>
      <tr><td>Inventories</td><td>-15</td><td>+8</td></tr>
    </table>
    <h2>Balance Sheet</h2>
    <table>
      <tr><th>Line item</th><th>2023</th><th>2022</th></tr>
      <tr><td>Inventories</td><td>1,806</td><td>2,176</td></tr>
      <tr><td>Total current assets</td><td>7,303</td><td>7,018</td></tr>
      <tr><td>Total assets</td><td>29,445</td><td>27,978</td></tr>
    </table>
    """
    out = table_pairs(html, "Give Inventories and Total current assets for 2023 and 2022")
    assert out is not None
    assert "Balance Sheet" in out
    assert "1,806" in out
    assert "-15" not in out


def test_table_pairs_handles_backtick_row_names() -> None:
    html = """
    <h2>Numeric Types</h2>
    <table>
      <tr><th>Name</th><th>Storage Size</th><th>Range</th></tr>
      <tr><td>integer</td><td>4 bytes</td><td>-2147483648 to +2147483647</td></tr>
      <tr><td>real</td><td>4 bytes</td><td>6 decimal digits precision</td></tr>
      <tr><td>double precision</td><td>8 bytes</td><td>15 decimal digits precision</td></tr>
    </table>
    """
    out = table_pairs(html, "For `real` and `double precision`, report Storage Size and Range.")
    assert out is not None
    assert "real — Storage Size: 4 bytes; Range: 6 decimal digits precision" in out
    assert "double precision — Storage Size: 8 bytes; Range: 15 decimal digits precision" in out
    assert "integer" not in out


def test_table_pairs_keeps_two_countries_in_medal_table() -> None:
    html = """
    <h2>2004 Summer Olympics medal table</h2>
    <table>
      <tr><th>Rank</th><th>NOC</th><th>Gold</th><th>Silver</th><th>Bronze</th><th>Total</th></tr>
      <tr><td>5</td><td>Japan</td><td>16</td><td>9</td><td>12</td><td>37</td></tr>
      <tr><td>20</td><td>Spain</td><td>3</td><td>11</td><td>6</td><td>20</td></tr>
      <tr><td>21</td><td>Other</td><td>1</td><td>1</td><td>1</td><td>3</td></tr>
    </table>
    """
    out = table_pairs(html, "Silver and bronze medals for Japan and Spain at Athens 2004")
    assert out is not None
    assert "Japan —" in out and "Silver: 9" in out and "Bronze: 12" in out
    assert "Spain —" in out and "Silver: 11" in out and "Bronze: 6" in out
    assert "Other" not in out
