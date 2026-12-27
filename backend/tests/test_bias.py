"""Tests for bias/promotional warning detection and comparison ranking."""

from fastapi.testclient import TestClient

from app.main import app
from app.search.provider import RawSearchHit


def test_affiliate_best_product_ranks_below_independent_comparison(monkeypatch) -> None:
    affiliate_hit = RawSearchHit(
        title="Best Cloud Storage 2026 - Top Pick!",
        url="https://reviews.example.org/best-storage?ref=partner",
        snippet="Sponsored post: we may earn an affiliate commission. Buy now for a limited time offer!",
        published_date="2026-02-01",
        trust_score=0.85,
        why_it_fits="Matched reviews.example.org",
    )
    independent_hit = RawSearchHit(
        title="Cloud Storage Benchmark & Trade-offs",
        url="https://engineering.example.net/storage-comparison",
        snippet="Tested 5 providers using median latency (14.2ms), 99.9% durability, and pros and cons.",
        published_date="2026-02-01",
        trust_score=0.80,
        why_it_fits="Matched engineering.example.net",
    )

    monkeypatch.setattr(
        "app.services.pipeline.search_web",
        lambda query, role="", freshness=None, max_results=10, source=None, account=None: (
            "tavily",
            [affiliate_hit, independent_hit],
        ),
    )

    client = TestClient(app)
    res = client.post("/find", json={"query": "which is the best cloud storage comparison"})
    assert res.status_code == 200
    data = res.json()

    # Affiliate page is kept (not removed), ranked below independent comparison, and flagged with a warning
    assert len(data["results"]) == 2
    assert data["results"][0]["url"] == independent_hit.url
    assert data["results"][1]["url"] == affiliate_hit.url
    assert data["results"][1]["trust"] < data["results"][0]["trust"]
    assert any("possibly biased source" in w["detail"] for w in data["warnings"])


def test_official_pricing_page_not_penalised_for_price_question(monkeypatch) -> None:
    official_hit = RawSearchHit(
        title="AcmeDB Pricing & Plans",
        url="https://acmedb.example.com/pricing",
        snippet="Start your free trial today. Pro plan is $29/month; Enterprise includes custom SLA.",
        published_date="2026-02-10",
        trust_score=0.85,
        why_it_fits="Matched acmedb.example.com",
    )
    blog_hit = RawSearchHit(
        title="AcmeDB Review",
        url="https://techblog.example.org/acmedb-review",
        snippet="Overview of AcmeDB features.",
        published_date="2026-01-05",
        trust_score=0.70,
        why_it_fits="Matched techblog.example.org",
    )

    monkeypatch.setattr(
        "app.services.pipeline.search_web",
        lambda query, role="", freshness=None, max_results=10, source=None, account=None: (
            "tavily",
            [official_hit, blog_hit],
        ),
    )

    client = TestClient(app)
    res = client.post("/find", json={"query": "AcmeDB pricing"})
    assert res.status_code == 200
    data = res.json()

    assert data["results"][0]["url"] == official_hit.url
    assert data["results"][0]["trust"] == 0.85
    assert not any("acmedb.example.com" in w["detail"] for w in data["warnings"])
