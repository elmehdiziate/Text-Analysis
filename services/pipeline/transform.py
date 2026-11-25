from datetime import datetime, timezone


# Turns Firestore documents (nested) into rows for the BigQuery tables (flat).
# Pure functions with no cloud calls, so they are easy to test.

METADATA_FIELDS = ["title", "author", "year", "genre"]


def to_text(moment):
    # BigQuery load jobs take timestamps as ISO 8601 text
    if moment is None:
        return None
    return moment.astimezone(timezone.utc).isoformat()


def book_row(file_hash, doc, loaded_at):
    # One row for the books table from one analyses/{hash} document
    metadata = doc.get("metadata") or {}
    sources = doc.get("metadata_source") or {}
    stats = doc.get("stats") or {}
    lengths = (doc.get("results") or {}).get("sentence_lengths") or {}

    row = {
        "file_hash": file_hash,
        "filenames": doc.get("filenames") or [],
        "size_bytes": doc.get("size_bytes"),
        "word_count": stats.get("word_count"),
        "sentence_count": stats.get("sentence_count"),
        "unique_words": stats.get("unique_words"),
        "hapax_count": stats.get("hapax_count"),
        "avg_word_length": stats.get("avg_word_length"),
        "longest_sentence": stats.get("longest_sentence"),
        "mean_sentence_length": lengths.get("mean"),
        "median_sentence_length": lengths.get("median"),
        "std_sentence_length": lengths.get("std_dev"),
        "analysis_seconds": doc.get("analysis_seconds"),
        "first_seen": to_text(doc.get("first_seen")),
        "last_seen": to_text(doc.get("last_seen")),
        "times_requested": doc.get("times_requested"),
        "loaded_at": to_text(loaded_at),
    }
    for field in METADATA_FIELDS:
        row[field] = metadata.get(field)
        row[f"{field}_source"] = sources.get(field)
    return row


def ranked_rows(file_hash, items):
    # [{"word": "mr", "count": 1154}, ...] -> one row per word, keeping its rank
    return [
        {"file_hash": file_hash, "rank": rank, "word": item["word"], "occurrences": item["count"]}
        for rank, item in enumerate(items or [], start=1)
    ]


def bucket_rows(file_hash, buckets):
    # [{"range": "1-5", "count": 1203}, ...] -> one row per range, in order
    return [
        {"file_hash": file_hash, "bucket_order": order, "length_range": b["range"], "occurrences": b["count"]}
        for order, b in enumerate(buckets or [], start=1)
    ]


def request_row(request_id, doc):
    # One row for the requests table from one requests/{id} document
    return {
        "request_id": request_id,
        "file_hash": doc["hash"],
        "filename": doc.get("filename"),
        "size_bytes": doc.get("size_bytes"),
        "cached": doc.get("cached"),
        "seconds": doc.get("seconds"),
        "analyses": doc.get("analyses") or [],
        "batch_id": doc.get("batch_id"),
        "batch_size": doc.get("batch_size"),
        "source": doc.get("source") or "api",
        "requested_at": to_text(doc["timestamp"]),
    }


def transform(books, requests, loaded_at=None):
    # books: list of (hash, document); requests: list of (id, document)
    # Returns the rows for every table
    loaded_at = loaded_at or datetime.now(timezone.utc)
    tables = {"books": [], "book_words": [], "book_openers": [], "book_length_buckets": [], "requests": []}

    for file_hash, doc in books:
        tables["books"].append(book_row(file_hash, doc, loaded_at))
        results = doc.get("results") or {}
        tables["book_words"] += ranked_rows(file_hash, results.get("word_frequency"))
        tables["book_openers"] += ranked_rows(file_hash, results.get("sentence_starts"))
        tables["book_length_buckets"] += bucket_rows(file_hash, (doc.get("stats") or {}).get("sentence_length_buckets"))

    for request_id, doc in requests:
        tables["requests"].append(request_row(request_id, doc))
    return tables


def check_rows(tables):
    # Data quality checks before anything is written: problems are returned as text
    problems = []
    for row in tables["books"]:
        if not row["file_hash"] or len(row["file_hash"]) != 64:
            problems.append(f"book with an invalid hash: {row['file_hash']!r}")
        if row["word_count"] is None or row["mean_sentence_length"] is None:
            problems.append(f"book {row['file_hash'][:12]} is missing its statistics")
    for row in tables["requests"]:
        if not row["file_hash"] or not row["requested_at"]:
            problems.append(f"request {row['request_id']} is missing its hash or time")
    return problems
