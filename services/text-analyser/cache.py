import hashlib
from datetime import datetime, timezone

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore


# One document per unique file content, keyed by its SHA-256 hash
ANALYSES_COLLECTION = "analyses"

# One document per submission, used later by the A5 pipeline
REQUESTS_COLLECTION = "requests"

_db = None


def get_db():
    # Create the Firestore client once and reuse it between requests
    global _db
    if _db is None:
        _db = firestore.Client()
    return _db


def file_hash(data):
    # Hash the raw bytes, never the filename, so renamed copies still match
    return hashlib.sha256(data).hexdigest()


def to_firestore(results):
    # Firestore cannot store a list inside a list, so
    # [["mr", 1154], ...] becomes [{"word": "mr", "count": 1154}, ...]
    stored = {}
    for name, value in results.items():
        if isinstance(value, list):
            stored[name] = [{"word": word, "count": count} for word, count in value]
        else:
            stored[name] = value
    return stored


def from_firestore(stored):
    # The reverse of to_firestore
    results = {}
    for name, value in stored.items():
        if isinstance(value, list):
            results[name] = [[item["word"], item["count"]] for item in value]
        else:
            results[name] = value
    return results


def get_entry(file_id):
    # Direct read by document ID: no query or index needed
    snapshot = get_db().collection(ANALYSES_COLLECTION).document(file_id).get()
    if not snapshot.exists:
        return None
    return snapshot.to_dict()


def save_entry(file_id, filename, size_bytes, results, stats, metadata, sources, seconds):
    # create() fails if the document already exists, so two identical files
    # analysed at the same moment can never overwrite each other
    now = datetime.now(timezone.utc)
    entry = {
        "hash": file_id,
        "filenames": [filename],
        "size_bytes": size_bytes,
        "results": to_firestore(results),
        "stats": stats,
        "metadata": metadata,
        "metadata_source": sources,   # "file" or "user" for each field
        "analysis_seconds": seconds,
        "first_seen": now,
        "last_seen": now,
        "times_requested": 1,
    }
    try:
        get_db().collection(ANALYSES_COLLECTION).document(file_id).create(entry)
        return entry
    except AlreadyExists:
        return None


def record_hit(file_id, filename, metadata, entry):
    # Count the request, remember the new filename and fill in
    # metadata only where nothing was stored before
    now = datetime.now(timezone.utc)
    updates = {
        "times_requested": firestore.Increment(1),
        "last_seen": now,
        "filenames": firestore.ArrayUnion([filename]),
    }
    stored_metadata = entry.get("metadata") or {}
    for field, value in metadata.items():
        if value and not stored_metadata.get(field):
            updates[f"metadata.{field}"] = value
            updates[f"metadata_source.{field}"] = "user"
    get_db().collection(ANALYSES_COLLECTION).document(file_id).update(updates)

    # Return the entry as it now looks, for the response
    entry["times_requested"] = entry.get("times_requested", 0) + 1
    entry["last_seen"] = now
    if filename not in entry["filenames"]:
        entry["filenames"].append(filename)
    sources = entry.get("metadata_source") or {}
    for field, value in metadata.items():
        if value and not stored_metadata.get(field):
            stored_metadata[field] = value
            sources[field] = "user"
    entry["metadata"] = stored_metadata
    entry["metadata_source"] = sources
    return entry


def log_request(file_id, filename, size_bytes, cached, seconds, analyses, metadata, batch):
    # One row per submission: what A5 needs for "cache hits vs fresh per day",
    # batch sizes and processing time against file size
    get_db().collection(REQUESTS_COLLECTION).add({
        "hash": file_id,
        "filename": filename,
        "size_bytes": size_bytes,
        "cached": cached,
        "seconds": seconds,
        "analyses": analyses,
        "metadata": metadata,
        "batch_id": batch["batch_id"],
        "batch_size": batch["batch_size"],
        "source": batch["source"],
        "timestamp": datetime.now(timezone.utc),
    })