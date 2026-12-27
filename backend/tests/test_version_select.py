"""Unit tests for version_select.py freshness cutoff and official-source ordering."""

from datetime import date

from app.retrieval.version_select import parse_as_of_date, source_rank, two_newest_series


def test_two_newest_series_skips_patches_and_prereleases() -> None:
    lines = [
        "3.5.0-rc1 2025-11-01",
        "3.4.1 2025-02-15",
        "3.4.0 2024-12-25",
        "3.3.6 2024-11-05",
        "3.3.0 2023-12-25",
        "3.2.0 2022-12-25",
    ]
    res = two_newest_series(lines, as_of=date(2025, 1, 31), major=3)
    assert res == [("3.4", date(2024, 12, 25)), ("3.3", date(2023, 12, 25))]


def test_two_newest_series_changes_with_as_of_date() -> None:
    lines = [
        "go1.24.0 released 2025-02-11",
        "go1.23.0 released 2024-08-13",
        "go1.22.0 released 2024-02-06",
    ]
    early = two_newest_series(lines, as_of=date(2024, 12, 31), major=1)
    later = two_newest_series(lines, as_of=date(2025, 3, 1), major=1)
    assert early == [("1.23", date(2024, 8, 13)), ("1.22", date(2024, 2, 6))]
    assert later == [("1.24", date(2025, 2, 11)), ("1.23", date(2024, 8, 13))]


def test_two_newest_series_respects_keep_filter_for_lts() -> None:
    lts = {(5, 2), (4, 2), (3, 2)}
    lines = [
        "5.2.0 April 2, 2025",
        "5.1.0 August 7, 2024",
        "5.0.0 December 4, 2023",
        "4.2.0 April 3, 2023",
    ]
    res = two_newest_series(
        lines,
        as_of=date(2025, 12, 31),
        keep=lambda ma, mi: (ma, mi) in lts,
    )
    assert res == [("5.2", date(2025, 4, 2)), ("4.2", date(2023, 4, 3))]


def test_parse_as_of_date_variants() -> None:
    assert parse_as_of_date("As of December 31, 2025, list releases") == date(2025, 12, 31)
    assert parse_as_of_date("As of March 1, 2025, when did Go ship?") == date(2025, 3, 1)
    assert parse_as_of_date("As of 2025-06-01, SQLite releases") == date(2025, 6, 1)
    assert parse_as_of_date("No date cutoff here") is None


def test_source_rank_prefers_canonical_official_over_draft_and_mirror() -> None:
    official = {"docs.djangoproject.com", "sqlite.org"}
    assert source_rank("https://docs.djangoproject.com/en/5.2/releases/5.2/", official) == 0
    assert source_rank("https://docs.djangoproject.com/en/dev/releases/5.2/", official) == 1
    assert source_rank("https://docs.djangoproject.com/fr/5.2/releases/5.2/", official) == 1
    assert source_rank("https://someblog.example.com/django-5-2", official) == 2

