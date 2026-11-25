import operator
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from flask import Flask, request as flask_request

sys.path.insert(0, str(Path(__file__).parent.parent))

import main
import warehouse
from test_transform import BOOK, REQUEST

OPS = {">": operator.gt, "<=": operator.le}
NOW = datetime.now(timezone.utc)


# ---------- in-memory Firestore ----------

class Doc:
    def __init__(self, doc_id, data):
        self.id, self._data = doc_id, data

    def to_dict(self):
        return dict(self._data)


class Count:
    def __init__(self, value):
        self.value = value


class Query:
    def __init__(self, docs, filters=()):
        self.docs, self.filters = docs, list(filters)

    def where(self, filter):
        return Query(self.docs, self.filters + [filter])

    def stream(self):
        for doc_id, data in self.docs.items():
            if all(OPS[f.op_string](data[f.field_path], f.value) for f in self.filters):
                yield Doc(doc_id, data)

    def count(self, alias):
        query = self

        class Getter:
            def get(self):
                return [[Count(sum(1 for _ in query.stream()))]]
        return Getter()


class FakeFirestore:
    def __init__(self):
        self.data = {"analyses": {}, "requests": {}}

    def collection(self, name):
        return Query(self.data[name])


# ---------- in-memory warehouse with the same behaviour as warehouse.py ----------

class FakeWarehouse:
    def __init__(self):
        self.tables = {name: {} for name in warehouse.KEYS}
        self.staging = {}
        self.runs = []

    def read_watermark(self):
        marks = [r["watermark_to"] for r in self.runs if r["status"] == "success"]
        return max(datetime.fromisoformat(m) for m in marks) if marks else None

    def load_staging(self, name, rows):
        self.staging[name] = list(rows)

    def merge(self, name, since=None):
        affected = 0
        for row in self.staging[name]:
            key = tuple(row[k] for k in warehouse.KEYS[name])
            if key not in self.tables[name]:
                self.tables[name][key] = row
                affected += 1
            elif name == "books":
                self.tables[name][key] = row
                affected += 1
        return affected

    def drop_staging(self, name):
        self.staging.pop(name, None)

    def count_rows(self, name, until=None, time_column=None):
        rows = self.tables[name].values()
        if until is not None:
            rows = [r for r in rows if datetime.fromisoformat(r[time_column]) <= until]
        return len(list(rows))

    def record_run(self, run):
        self.runs.append(dict(run))


class Clock:
    def __init__(self):
        self.time = NOW

    def __call__(self):
        return self.time


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(main, "now", c)
    return c


@pytest.fixture
def env(monkeypatch, clock):
    db, wh = FakeFirestore(), FakeWarehouse()
    monkeypatch.setattr(main, "_db", db)
    for name in ["read_watermark", "load_staging", "merge", "drop_staging", "count_rows", "record_run"]:
        monkeypatch.setattr(warehouse, name, getattr(wh, name))
    return db, wh


app = Flask(__name__)


def run(body=None):
    with app.test_request_context("/", method="POST", json=body or {}):
        return main.run_pipeline(flask_request)


def add_book(db, file_hash, minutes_ago):
    when = NOW - timedelta(minutes=minutes_ago)
    db.data["analyses"][file_hash] = {**BOOK, "first_seen": when, "last_seen": when}


def add_request(db, request_id, file_hash, minutes_ago):
    db.data["requests"][request_id] = {**REQUEST, "hash": file_hash, "timestamp": NOW - timedelta(minutes=minutes_ago)}


# ---------- tests ----------

def test_first_run_copies_everything(env):
    db, wh = env
    add_book(db, "a" * 64, 60); add_book(db, "b" * 64, 30)
    add_request(db, "r1", "a" * 64, 60); add_request(db, "r2", "b" * 64, 30)
    body, status = run()
    assert status == 200 and body["status"] == "success" and body["checks_passed"]
    assert len(wh.tables["books"]) == 2 and len(wh.tables["requests"]) == 2
    assert len(wh.tables["book_words"]) == 4          # 2 words per book
    assert body["new_books"] == 2 and body["requests_loaded"] == 2


def test_second_run_with_no_changes_copies_nothing(env):
    db, wh = env
    add_book(db, "a" * 64, 60); add_request(db, "r1", "a" * 64, 60)
    run()
    body, status = run()
    assert status == 200
    assert body["requests_loaded"] == 0 and body["new_books"] == 0
    assert len(wh.tables["requests"]) == 1


def test_only_new_requests_are_copied(env, clock):
    db, wh = env
    add_book(db, "a" * 64, 60); add_request(db, "r1", "a" * 64, 60)
    run()
    # an hour later: the book was requested again 10 minutes after the first run
    clock.time = NOW + timedelta(hours=1)
    add_request(db, "r2", "a" * 64, -10)
    db.data["analyses"]["a" * 64]["last_seen"] = NOW + timedelta(minutes=10)
    db.data["analyses"]["a" * 64]["times_requested"] = 4
    body, _ = run()
    assert body["requests_loaded"] == 1 and body["new_books"] == 0
    assert wh.tables["books"][("a" * 64,)]["times_requested"] == 4     # the book row was updated
    assert len(wh.tables["book_words"]) == 2                           # word rows not duplicated


def test_recent_requests_wait_for_the_next_run(env, clock):
    db, wh = env
    add_book(db, "a" * 64, 60)
    add_request(db, "old", "a" * 64, 60)
    add_request(db, "just_now", "a" * 64, 0.5)        # inside the 2-minute safety lag
    body, _ = run()
    assert body["requests_loaded"] == 1
    assert ("just_now",) not in wh.tables["requests"]
    # the next run picks it up
    clock.time = NOW + timedelta(hours=1)
    body, _ = run()
    assert body["requests_loaded"] == 1 and ("just_now",) in wh.tables["requests"]


def test_late_arriving_record_is_detected_not_lost(env, clock):
    # A write delayed by more than the safety lag lands behind the watermark:
    # the reconciliation check fails the run instead of silently missing it
    db, wh = env
    add_book(db, "a" * 64, 60); add_request(db, "r1", "a" * 64, 60)
    run()
    clock.time = NOW + timedelta(hours=1)
    add_request(db, "late", "a" * 64, 30)             # timestamped before the last watermark
    body, status = run()
    assert status == 500 and "Reconciliation failed" in body["message"]


def test_book_touched_in_the_last_minutes_still_reconciles(env):
    db, wh = env
    add_book(db, "a" * 64, 60)
    db.data["analyses"]["a" * 64]["last_seen"] = NOW - timedelta(seconds=30)
    body, status = run()
    assert status == 200 and body["checks_passed"]


def test_trigger_type_is_recorded(env):
    run({"trigger": "scheduled"}); run()
    assert [r["trigger"] for r in env[1].runs] == ["scheduled", "manual"]


def test_failed_run_does_not_move_the_watermark(env, monkeypatch):
    db, wh = env
    add_book(db, "a" * 64, 60); add_request(db, "r1", "a" * 64, 60)

    def broken(name, rows):
        raise RuntimeError("BigQuery unavailable")
    monkeypatch.setattr(warehouse, "load_staging", broken)
    body, status = run()
    assert status == 500 and body["status"] == "failed"
    assert wh.read_watermark() is None                 # next run retries the same window

    monkeypatch.setattr(warehouse, "load_staging", wh.load_staging)
    body, status = run()
    assert status == 200 and len(wh.tables["requests"]) == 1


def test_bad_data_is_rejected_before_writing(env):
    db, wh = env
    add_book(db, "a" * 64, 60)
    db.data["analyses"]["a" * 64]["stats"] = {}
    body, status = run()
    assert status == 500 and "quality checks failed" in body["message"]
    assert wh.tables["books"] == {}


def test_reconciliation_detects_missing_rows(env, monkeypatch):
    db, wh = env
    add_book(db, "a" * 64, 60)
    monkeypatch.setattr(warehouse, "merge", lambda name, since=None: 0)   # loads silently lost
    body, status = run()
    assert status == 500 and "Reconciliation failed" in body["message"]


def test_running_twice_never_duplicates(env):
    db, wh = env
    add_book(db, "a" * 64, 60); add_request(db, "r1", "a" * 64, 60)
    run()
    wh.runs.clear()                                    # forget the watermark: same window again
    body, status = run()
    assert status == 200
    assert len(wh.tables["requests"]) == 1 and len(wh.tables["book_words"]) == 2


def test_full_reload_repairs_a_late_record(env, clock):
    db, wh = env
    add_book(db, "a" * 64, 60); add_request(db, "r1", "a" * 64, 60)
    run()
    clock.time = NOW + timedelta(hours=1)
    add_request(db, "late", "a" * 64, 30)
    assert run()[1] == 500                              # incremental run detects the gap
    body, status = run({"full": True})                 # full reload fills it
    assert status == 200 and body["mode"] == "full"
    assert ("late",) in wh.tables["requests"] and len(wh.tables["requests"]) == 2
    assert run()[1] == 200                              # incremental runs succeed again


def test_run_record_matches_the_pipeline_runs_schema(env):
    import json
    columns = {c["name"] for c in json.loads((Path(__file__).parent.parent / "schemas" / "pipeline_runs.json").read_text())}
    run()
    assert set(env[1].runs[0]) <= columns
