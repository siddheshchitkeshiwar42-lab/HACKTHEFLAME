"""Unit tests for claim_slice.py and accepted-source court/PEP routing."""

from app.retrieval.claim_slice import claim_slice, majority_only, sentences
from app.search.provider import _accepted_source_adjustment, _direct_us_report_hit


def test_majority_only_drops_syllabus_and_dissent() -> None:
    paragraphs = [
        "Syllabus: Summary of the dispute prepared by the reporter of decisions.",
        "Chief Justice Warren delivered the opinion of the Court.",
        "We conclude that separate educational facilities are inherently unequal.",
        "Mr. Justice Harlan, dissenting.",
        "I would reach the opposite conclusion based on prior precedent.",
    ]
    kept = majority_only(paragraphs)
    joined = " ".join(kept)
    assert "Syllabus:" not in joined
    assert "inherently unequal" in joined
    assert "dissenting" not in joined
    assert "opposite conclusion" not in joined


def test_sentences_preserves_legal_abbreviations_and_strips_page_markers() -> None:
    text = "See Brown v. Board, 347 U.S. 483 (1954) [347 U.S. 483, 495]. The Court held it unconstitutional."
    parts = sentences(text)
    assert len(parts) == 2
    assert "347 U.S. 483" in parts[0]
    assert "[347 U.S. 483, 495]" not in parts[0]
    assert parts[1] == "The Court held it unconstitutional."


def test_claim_slice_returns_deciding_sentence_without_dissent() -> None:
    paragraphs = [
        "Syllabus: Background summary about public schools.",
        "Chief Justice Warren delivered the opinion of the Court.",
        "Early history of litigation in the lower courts.",
        "We conclude that in the field of public education the doctrine of separate but equal has no place. Separate educational facilities are inherently unequal.",
        "This ends the majority discussion of equal protection.",
        "Justice Smith, dissenting.",
        "Separate educational facilities should be permitted under my view.",
    ]
    out = claim_slice(paragraphs, "Racially segregated public schools can provide equal educational facilities")
    assert out is not None
    assert "inherently unequal" in out
    assert "Syllabus:" not in out
    assert "should be permitted" not in out


def test_direct_us_report_hit_builds_cornell_lii_url() -> None:
    hit = _direct_us_report_hit(
        "Does Brown v. Board, 347 U.S. 483 (1954) back the claim?",
        role=None,
        freshness=None,
    )
    assert hit is not None
    assert hit.url == "https://www.law.cornell.edu/supremecourt/text/347/483"
    assert hit.trust_score >= 0.95


def test_accepted_source_adjustment_prefers_pep_and_court_sources() -> None:
    q_court = "Does Gideon v. Wainwright, 372 U.S. 335 back the claim?"
    assert _accepted_source_adjustment("https://www.law.cornell.edu/supremecourt/text/372/335", q_court) > 0
    assert _accepted_source_adjustment("https://en.wikipedia.org/wiki/Gideon_v._Wainwright", q_court) < 0

    q_pep = "Use the accepted Python proposal for removing obsolete standard-library modules"
    assert _accepted_source_adjustment("https://peps.python.org/pep-0594/", q_pep) > 0
    assert _accepted_source_adjustment("https://docs.python.org/3/whatsnew/3.13.html", q_pep) < 0

