import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from google.cloud import bigquery

sys.path.insert(0, str(Path(__file__).parent.parent))

from transform import check_rows, transform

SCHEMAS = Path(__file__).parent.parent / "schemas"
HASH = "a" * 64
WHEN = datetime(2026, 11, 18, 21, 2, 53, tzinfo=timezone.utc)

BOOK = {
    "hash": HASH,
    "filenames": ["Emma.txt", "emma_copy.txt"],
    "size_bytes": 931000,
    "results": {
        "word_frequency": [{"word": "mr", "count": 1154}, {"word": "emma", "count": 865}],
        "sentence_starts": [{"word": "i", "count": 1019}],
        "sentence_lengths": {"mean": 20.09, "median": 14, "std_dev": 17.9},
    },
    "stats": {
        "word_count": 161972, "sentence_count": 8061, "unique_words": 7091, "hapax_count": 2745,
        "avg_word_length": 4.23, "longest_sentence": 174,
        "sentence_length_buckets": [{"range": "1-5", "count": 900}, {"range": "6-10", "count": 1500}],
    },
    "metadata": {"title": "Emma", "author": "Jane Austen", "year": 1815},
    "metadata_source": {"title": "file", "author": "file", "year": "user"},
    "analysis_seconds": 0.49,
    "first_seen": WHEN, "last_seen": WHEN, "times_requested": 3,
}

REQUEST = {"hash": HASH, "filename": "Emma.txt", "size_bytes": 931000, "cached": True, "seconds": 0.04,
           "analyses": ["word_frequency"], "batch_id": "b1", "batch_size": 3, "source": "webapp", "timestamp": WHEN}


def schema_columns(table):
    return {c["name"] for c in json.loads((SCHEMAS / f"{table}.json").read_text())}


def test_one_book_becomes_rows_in_four_tables():
    tables = transform([(HASH, BOOK)], [])
    assert len(tables["books"]) == 1
    assert [r["word"] for r in tables["book_words"]] == ["mr", "emma"]
    assert [r["rank"] for r in tables["book_words"]] == [1, 2]
    assert tables["book_openers"][0] == {"file_hash": HASH, "rank": 1, "word": "i", "occurrences": 1019}
    assert [r["length_range"] for r in tables["book_length_buckets"]] == ["1-5", "6-10"]


def test_book_row_flattens_metadata_and_sources():
    row = transform([(HASH, BOOK)], [])["books"][0]
    assert (row["title"], row["author"], row["year"], row["genre"]) == ("Emma", "Jane Austen", 1815, None)
    assert (row["title_source"], row["year_source"], row["genre_source"]) == ("file", "user", None)
    assert row["mean_sentence_length"] == 20.09 and row["median_sentence_length"] == 14
    assert row["first_seen"] == "2026-11-18T21:02:53+00:00"


def test_request_row():
    row = transform([], [("req1", REQUEST)])["requests"][0]
    assert row["request_id"] == "req1" and row["cached"] is True
    assert row["requested_at"] == "2026-11-18T21:02:53+00:00"


def test_missing_source_defaults_to_api():
    old = dict(REQUEST); del old["source"]
    assert transform([], [("r", old)])["requests"][0]["source"] == "api"


def test_every_row_matches_its_bigquery_schema():
    # Every key we produce must be a column, and every REQUIRED column must be filled
    tables = transform([(HASH, BOOK)], [("req1", REQUEST)])
    for table, rows in tables.items():
        columns = json.loads((SCHEMAS / f"{table}.json").read_text())
        names = {c["name"] for c in columns}
        required = {c["name"] for c in columns if c["mode"] == "REQUIRED"}
        for row in rows:
            assert set(row) <= names, f"{table}: unknown columns {set(row) - names}"
            assert all(row.get(c) not in (None, "") for c in required), f"{table}: missing required"
        # and the schema itself is valid for BigQuery
        [bigquery.SchemaField.from_api_repr(c) for c in columns]


def test_books_cover_all_schema_columns():
    row = transform([(HASH, BOOK)], [])["books"][0]
    assert set(row) == schema_columns("books")


def test_quality_checks_pass_on_good_data():
    assert check_rows(transform([(HASH, BOOK)], [("req1", REQUEST)])) == []


def test_quality_checks_catch_bad_data():
    broken = dict(BOOK); broken["stats"] = {}; broken["results"] = {}
    problems = check_rows(transform([("short", broken)], []))
    assert any("invalid hash" in p for p in problems)
    assert any("missing its statistics" in p for p in problems)
