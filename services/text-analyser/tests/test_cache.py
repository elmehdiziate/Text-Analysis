import copy
import io
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
from flask import Flask, request as flask_request
from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore

sys.path.insert(0, str(Path(__file__).parent.parent))

import cache
import main

TINY = (Path(__file__).parent / "fixtures" / "tiny.txt").read_bytes()


# ---------- a small in-memory stand-in for Firestore ----------

def check_no_nested_lists(value):
    # Real Firestore rejects a list directly inside a list
    if isinstance(value, list):
        for item in value:
            if isinstance(item, list):
                raise ValueError("Nested arrays are not supported")
            check_no_nested_lists(item)
    elif isinstance(value, dict):
        for item in value.values():
            check_no_nested_lists(item)


class FakeSnapshot:
    def __init__(self, data):
        self.exists = data is not None
        self._data = copy.deepcopy(data)

    def to_dict(self):
        return copy.deepcopy(self._data)


class FakeDocument:
    def __init__(self, store, doc_id):
        self.store, self.doc_id = store, doc_id

    def get(self):
        return FakeSnapshot(self.store.get(self.doc_id))

    def create(self, data):
        if self.doc_id in self.store:
            raise AlreadyExists("exists")
        check_no_nested_lists(data)
        self.store[self.doc_id] = copy.deepcopy(data)

    def update(self, updates):
        doc = self.store[self.doc_id]
        for key, value in updates.items():
            target, field = doc, key
            if "." in key:
                parent, field = key.split(".", 1)
                target = doc.setdefault(parent, {})
            if isinstance(value, firestore.Increment):
                target[field] = target.get(field, 0) + value.value
            elif isinstance(value, firestore.ArrayUnion):
                for item in value.values:
                    if item not in target.setdefault(field, []):
                        target[field].append(item)
            else:
                target[field] = value


class FakeCollection:
    def __init__(self, store):
        self.store = store

    def document(self, doc_id):
        return FakeDocument(self.store, doc_id)

    def add(self, data):
        self.store[f"auto-{len(self.store)}"] = copy.deepcopy(data)


class FakeClient:
    def __init__(self):
        self.collections = {}

    def collection(self, name):
        return FakeCollection(self.collections.setdefault(name, {}))


@pytest.fixture
def db(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(cache, "_db", client)
    return client


app = Flask(__name__)


def call(data=TINY, filename="tiny.txt", **form):
    body = {"file": (io.BytesIO(data), filename), **form}
    with app.test_request_context("/", method="POST", data=body, content_type="multipart/form-data"):
        result = main.analyse(flask_request)
    return result if isinstance(result, tuple) else (result, 200)


# ---------- tests ----------

def test_first_request_is_a_miss_and_is_saved(db):
    body, status = call()
    assert status == 200 and body["cached"] is False
    assert body["hash"] in db.collections["analyses"]
    assert body["catalogue"]["times_requested"] == 1


def test_second_request_is_a_hit_with_same_results(db):
    first, _ = call()
    second, _ = call()
    assert second["cached"] is True
    # compared as JSON, which is what the web app actually receives
    assert json.dumps(second["results"]) == json.dumps(first["results"])
    assert second["catalogue"]["times_requested"] == 2


def test_renamed_duplicate_is_recognised(db):
    call(filename="Emma.txt")
    body, _ = call(filename="emma_copy.txt")
    assert body["cached"] is True
    assert body["catalogue"]["filenames"] == ["Emma.txt", "emma_copy.txt"]


def test_different_content_is_a_miss(db):
    call()
    body, _ = call(data=TINY + b" One more sentence.")
    assert body["cached"] is False
    assert len(db.collections["analyses"]) == 2


def test_cached_entry_serves_any_combination(db):
    call(analyses="word_frequency")
    body, _ = call(analyses="sentence_lengths")
    assert body["cached"] is True
    assert list(body["results"]) == ["sentence_lengths"]
    assert body["results"]["sentence_lengths"]["median"] == 5


def test_word_lists_round_trip_through_firestore(db):
    first, _ = call()
    second, _ = call()
    assert second["results"]["word_frequency"][0] == ["apples", 4]
    assert json.dumps(first["results"]["word_frequency"]) == json.dumps(second["results"]["word_frequency"])


def test_metadata_fills_gaps_but_never_overwrites(db):
    call(author="Jane Austen")
    body, _ = call(author="Someone Else", genre="Romance", year="1815")
    assert body["catalogue"]["metadata"] == {"author": "Jane Austen", "genre": "Romance", "year": 1815}


def test_invalid_year_is_ignored(db):
    body, _ = call(year="next year")
    assert body["catalogue"]["metadata"] == {}


def test_every_submission_is_logged(db):
    call()
    call(filename="copy.txt")
    log = list(db.collections["requests"].values())
    assert [row["cached"] for row in log] == [False, True]
    assert log[1]["filename"] == "copy.txt"


def test_parallel_duplicate_does_not_overwrite(db):
    # Simulate another instance caching the same file between our lookup and our save
    file_id = cache.file_hash(TINY)
    real_get = cache.get_entry
    calls = {"n": 0}

    def get_then_race(fid):
        calls["n"] += 1
        if calls["n"] == 1:
            cache.save_entry(fid, "other.txt", len(TINY), {"sentence_lengths": {"mean": 1}}, {}, {}, {}, 0.1)
            return None
        return real_get(fid)

    main.get_entry = get_then_race
    try:
        body, status = call()
    finally:
        main.get_entry = real_get
    assert status == 200 and body["cached"] is False
    assert db.collections["analyses"][file_id]["filenames"] == ["other.txt"]


def test_analysis_still_works_when_firestore_is_down(db, monkeypatch):
    def broken(_):
        raise RuntimeError("Firestore unavailable")
    monkeypatch.setattr(main, "get_entry", broken)
    body, status = call()
    assert status == 200 and body["cached"] is False
    assert "catalogue" not in body
    assert "requests" not in db.collections


def test_invalid_text_is_rejected_and_not_cached(db):
    body, status = call(data=b"\xff\xfe\x00binary")
    assert status == 400
    assert not db.collections.get("analyses")


def test_style_stats_are_stored(db):
    body, _ = call()
    stats = body["catalogue"]["stats"]
    assert stats["word_count"] == 36 and stats["sentence_count"] == 7
    assert stats["unique_words"] == 25 and stats["hapax_count"] == 18
    assert stats["longest_sentence"] == 9
    assert [b["count"] for b in stats["sentence_length_buckets"]] == [4, 3, 0, 0, 0, 0, 0]


def test_top_200_stored_but_top_50_returned(db):
    # Emma if it is available, otherwise 300 made-up letter-only words
    big = Path(__file__).parent.parent.parent.parent / "sample_texts" / "Emma.txt"
    letters = "abcdefghijklmnopqrstuvwxyz"
    made_up = [f"zz{letters[i // 26]}{letters[i % 26]}" for i in range(300)]
    data = big.read_bytes() if big.exists() else " ".join(f"The {w} came." for w in made_up).encode()
    body, _ = call(data=data, filename="Emma.txt", analyses="word_frequency")
    stored = db.collections["analyses"][body["hash"]]["results"]["word_frequency"]
    assert len(body["results"]["word_frequency"]) == 50
    assert len(stored) == 200
    again, _ = call(data=data, filename="Emma.txt", analyses="word_frequency")
    assert again["cached"] is True and len(again["results"]["word_frequency"]) == 50


def test_title_and_batch_details_are_recorded(db):
    call(title="A Tiny Story", batch_id="batch-1", batch_size="3", source="webapp")
    entry = next(iter(db.collections["analyses"].values()))
    row = next(iter(db.collections["requests"].values()))
    assert entry["metadata"]["title"] == "A Tiny Story"
    assert (row["batch_id"], row["batch_size"], row["source"]) == ("batch-1", 3, "webapp")
    assert row["size_bytes"] == len(TINY)


def test_direct_api_calls_are_labelled(db):
    call()
    row = next(iter(db.collections["requests"].values()))
    assert (row["batch_id"], row["batch_size"], row["source"]) == (None, 1, "api")


# ---------- title and author read from the file ----------

GUTENBERG = (b"Emma\n\nby Jane Austen\n\nCHAPTER I\n\nEmma Woodhouse was clever. She was rich.\n"
             b"*** END OF THE PROJECT GUTENBERG EBOOK EMMA ***\nLicence text.")


def test_title_and_author_detected_from_gutenberg_file(db):
    body, _ = call(data=GUTENBERG, filename="whatever.txt")
    card = body["catalogue"]
    assert card["metadata"] == {"title": "Emma", "author": "Jane Austen"}
    assert card["metadata_source"] == {"title": "file", "author": "file"}


def test_typed_values_override_detected_ones(db):
    body, _ = call(data=GUTENBERG, author="J. Austen", year="1815")
    card = body["catalogue"]
    assert card["metadata"] == {"title": "Emma", "author": "J. Austen", "year": 1815}
    assert card["metadata_source"] == {"title": "file", "author": "user", "year": "user"}


def test_plain_text_files_get_nothing_detected(db):
    body, _ = call(data=b"Notes written by my supervisor. Nothing else here.")
    assert body["catalogue"]["metadata"] == {}


def test_gaps_filled_later_are_marked_as_user(db):
    call(data=GUTENBERG)
    body, _ = call(data=GUTENBERG, genre="Romance")
    assert body["catalogue"]["metadata_source"]["genre"] == "user"
    assert body["catalogue"]["metadata_source"]["author"] == "file"


SAMPLES = Path(__file__).parent.parent.parent.parent / "sample_texts"
EXPECTED = {
    "Emma.txt": ("Emma", "Jane Austen"),
    "PrideAndPrejudice.txt": ("Pride and Prejudice", "Jane Austen"),
    "AStudyInScarlet.txt": ("A Study in Scarlet", "Arthur Conan Doyle"),
    "HoundOfTheBaskervilles.txt": ("The Hound of the Baskervilles", "A. Conan Doyle"),
    "Ulysses.txt": ("Ulysses", "James Joyce"),
    "ATaleOfTwoCities.txt": ("A Tale of Two Cities", "Charles Dickens"),
    "ThePictureOfDorianGray.txt": ("The Picture of Dorian Gray", "Oscar Wilde"),
}


@pytest.mark.parametrize("name, expected", EXPECTED.items())
def test_detection_on_sample_books(name, expected):
    from book_details import detect_details
    if not (SAMPLES / name).exists():
        pytest.skip(f"{name} not found in sample_texts")
    details = detect_details((SAMPLES / name).read_text(encoding="utf-8-sig"))
    assert (details["title"], details["author"]) == expected