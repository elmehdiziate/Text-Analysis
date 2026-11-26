import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import app as webapp
import reports

TODAY = date(2026, 11, 25)


def fake_rows():
    # The same shape BigQuery returns for each query
    return {
        "library": [{"books": 2, "requests": 3, "hit_rate": 1 / 3, "seconds_saved": 0.4,
                     "words": 300000, "authors": 2, "today": TODAY}],
        "refreshed": [{"refreshed": None}],
        "authors": [{"author_name": "Jane Austen", "books": 1, "mean_sentence_length": 22.0, "richness": 17.9},
                    {"author_name": "James Joyce", "books": 1, "mean_sentence_length": 11.0, "richness": 38.0}],
        "distinctive": [{"author_name": "Jane Austen", "word": "emma"},
                        {"author_name": "Jane Austen", "word": "darcy"},
                        {"author_name": "James Joyce", "word": "bloom"}],
        "similar": [{"book_title": "Emma", "other_title": "Ulysses", "similarity": 0.05}],
        "decades": [],
        "openers": [{"word": "i", "occurrences": 10}],
        "activity": [{"request_date": TODAY, "analysed": 1, "from_cache": 2}],
    }


def test_bar_widths_are_relative_to_the_largest():
    assert reports.widths([22.0, 11.0]) == [100.0, 50.0]
    assert reports.widths([]) == []
    assert reports.widths([0, 0]) == [0.0, 0.0]


def test_distinctive_words_grouped_per_author_in_order():
    cards = reports.word_cards(fake_rows()["distinctive"])
    assert cards == [{"author": "Jane Austen", "words": ["emma", "darcy"]},
                     {"author": "James Joyce", "words": ["bloom"]}]


def test_activity_has_every_day_even_without_submissions():
    days = reports.activity_days(fake_rows()["activity"], TODAY)
    assert len(days) == reports.ACTIVITY_DAYS
    assert days[-1]["day"] == TODAY and days[-1]["cache_height"] == 66.7
    assert days[0]["analysed"] == 0 and days[0]["from_cache"] == 0


def test_page_renders_from_bigquery_rows(monkeypatch):
    monkeypatch.setattr(reports, "run_all", lambda: (fake_rows(), 5 * 1024 * 1024))
    monkeypatch.setitem(reports._cache, "report", None)
    page = webapp.app.test_client().get("/insights")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "emma, darcy" in html and "Ulysses" in html and "5.0 MB" in html


def test_page_explains_when_bigquery_is_down(monkeypatch):
    def broken():
        raise RuntimeError("BigQuery unavailable")
    monkeypatch.setattr(reports, "run_all", broken)
    monkeypatch.setitem(reports._cache, "report", None)
    page = webapp.app.test_client().get("/insights")
    assert page.status_code == 503
    assert "cannot be loaded right now" in page.get_data(as_text=True)


def test_report_is_reused_for_a_few_minutes(monkeypatch):
    calls = []
    def counting():
        calls.append(1)
        return fake_rows(), 0
    monkeypatch.setattr(reports, "run_all", counting)
    monkeypatch.setitem(reports._cache, "report", None)
    reports.library_report(); reports.library_report()
    assert len(calls) == 1