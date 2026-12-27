"""General SEC EDGAR XBRL adapter for any sec.gov/Archives/edgar/data/<cik>/<accn>/ URL."""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse

import httpx

_SEC_URL_RE = re.compile(r"/Archives/edgar/data/(\d+)/(\d{18})(?:/|$)", re.IGNORECASE)
_KEY_TAGS = (
    ("Assets", "Total assets"),
    ("AssetsCurrent", "Total current assets"),
    ("CashAndCashEquivalentsAtCarryingValue", "Cash and cash equivalents"),
    ("ShortTermInvestments", "Short-term investments"),
    ("MarketableSecuritiesCurrent", "Short-term marketable securities"),
    ("InventoryNet", "Inventories"),
    ("PropertyPlantAndEquipmentNet", "Property, plant and equipment, net"),
    ("Goodwill", "Goodwill"),
    ("DeferredIncomeTaxAssetsNet", "Deferred income tax assets, net"),
    ("DeferredTaxAssetsNet", "Deferred tax assets, net"),
    ("DeferredIncomeTaxAssetsNoncurrent", "Deferred income tax assets, noncurrent"),
    ("DeferredTaxAssetsLiabilitiesNet", "Deferred tax assets (net of liabilities)"),
    ("DeferredTaxAssetsNetNoncurrent", "Deferred taxes (asset, noncurrent)"),
    ("LiabilitiesCurrent", "Total current liabilities"),
    ("Liabilities", "Total liabilities"),
    ("StockholdersEquity", "Total stockholders' equity"),
)


def parse_sec_filing_url(url: str) -> tuple[str, str] | None:
    """Return (cik_10, formatted_accn) if url is an SEC EDGAR filing archive URL."""
    parsed = urlparse(url)
    if not (parsed.hostname or "").lower().endswith("sec.gov"):
        return None
    m = _SEC_URL_RE.search(parsed.path)
    if not m:
        return None
    cik = m.group(1).zfill(10)
    raw_accn = m.group(2)
    accn = f"{raw_accn[:10]}-{raw_accn[10:12]}-{raw_accn[12:]}"
    return cik, accn


def fetch_sec_balance_sheet_markdown(url: str) -> str | None:
    """Fetch exact balance-sheet facts for the filing's accession number via SEC XBRL API."""
    parsed = parse_sec_filing_url(url)
    if not parsed:
        return None
    cik, accn = parsed

    api_url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    ua = os.getenv("AGENTSEEK_USER_AGENT", "AgentSeekHackathon admin@agentseek.example")
    try:
        resp = httpx.get(
            api_url,
            headers={"User-Agent": ua, "Accept-Encoding": "gzip, deflate"},
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return None

    entity_name = data.get("entityName") or f"CIK {cik}"
    us_gaap = (data.get("facts") or {}).get("us-gaap") or {}

    rows: list[tuple[str, str, dict[str, float]]] = []
    all_dates: set[str] = set()

    for tag, fallback_label in _KEY_TAGS:
        fact = us_gaap.get(tag)
        if not fact:
            continue
        usd_entries = (fact.get("units") or {}).get("USD") or []
        matching = [
            e
            for e in usd_entries
            if e.get("accn") == accn and e.get("end") and isinstance(e.get("val"), (int, float))
        ]
        if not matching:
            continue
        by_date: dict[str, float] = {}
        for e in matching:
            # Prefer instant balance-sheet values (no start date)
            end = str(e["end"])
            if end not in by_date or "start" not in e:
                by_date[end] = float(e["val"])
                all_dates.add(end)
        label = str(fact.get("label") or fallback_label)
        rows.append((tag, label, by_date))

    if not rows or not all_dates:
        return None

    dates = sorted(all_dates, reverse=True)[:2]
    lines = [
        f"## {entity_name} — Consolidated Balance Sheets (SEC XBRL, accession {accn}, USD millions)",
        "",
        "| Line item | " + " | ".join(dates) + " |",
        "| --- | " + " | ".join(["---"] * len(dates)) + " |",
    ]
    for tag, label, by_date in rows:
        vals = []
        for d in dates:
            if d in by_date:
                millions = by_date[d] / 1_000_000.0
                vals.append(f"{millions:,.2f}".rstrip("0").rstrip("."))
            else:
                vals.append("—")
        lines.append(f"| {label} ({tag}) | " + " | ".join(vals) + " |")

    return "\n".join(lines)

