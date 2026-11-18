import time

import functions_framework

from text_analyser import prepare, word_frequency, sentences_start, sentence_length_stats, text_stats
from book_details import detect_details, merge_details
from cache import (file_hash, from_firestore, get_entry,
                   log_request, record_hit, save_entry)

# Name the user sends -> function that runs that analysis
ANALYSES = {
    "word_frequency": word_frequency,
    "sentence_starts": sentences_start,
    "sentence_lengths": sentence_length_stats,
}

# The brief asks for the top 50 words; the catalogue keeps the top 200
# so the data warehouse sees more than each book's very top words
RETURNED_TOP_WORDS = 50
STORED_TOP_WORDS = 200


def read_metadata(form):
    # Optional title, author, year and genre typed by the user
    metadata = {}
    for field, limit in [("title", 200), ("author", 100), ("genre", 50)]:
        value = form.get(field, "").strip()[:limit]
        if value:
            metadata[field] = value
    year = form.get("year", "").strip()
    if year.isdigit() and 1000 <= int(year) <= 2100:
        metadata["year"] = int(year)
    return metadata


def read_batch(form):
    # Which batch this file belongs to (sent by the web app)
    batch_size = form.get("batch_size", "")
    return {
        "batch_id": form.get("batch_id", "")[:64] or None,
        "batch_size": int(batch_size) if batch_size.isdigit() else 1,
        "source": form.get("source", "api")[:20],
    }


def analyse_everything(sentences):
    # On a cache miss all three analyses are run, so any later
    # combination of analyses can be served from the cache
    return {
        "word_frequency": word_frequency(sentences, STORED_TOP_WORDS),
        "sentence_starts": sentences_start(sentences),
        "sentence_lengths": sentence_length_stats(sentences),
    }


def catalogue_card(entry):
    # What the web app shows on the book's library card
    return {
        "first_seen": entry["first_seen"].isoformat(),
        "times_requested": entry["times_requested"],
        "analysis_seconds": entry.get("analysis_seconds"),
        "filenames": entry["filenames"],
        "metadata": entry.get("metadata") or {},
        "metadata_source": entry.get("metadata_source") or {},
        "stats": entry.get("stats") or {},
    }


@functions_framework.http
def analyse(request):
    start = time.perf_counter()

    # Only file uploads are accepted
    if request.method != "POST":
        return {"error": "Use POST with a file upload."}, 405

    uploaded = request.files.get("file")
    if uploaded is None:
        return {"error": "No file uploaded. Send the text file in a form field called 'file'."}, 400

    # Read which analyses to run and reject unknown names before doing any work
    analyses_field = request.form.get("analyses", "")
    requested = [name.strip() for name in analyses_field.split(",") if name.strip()]
    if not requested:
        requested = list(ANALYSES)
    for name in requested:
        if name not in ANALYSES:
            return {"error": f"Unknown analysis: {name}", "valid_analyses": list(ANALYSES)}, 400

    data = uploaded.read()
    file_id = file_hash(data)
    typed = read_metadata(request.form)
    batch = read_batch(request.form)

    # 1. Look the file up in the cache by its hash
    try:
        entry = get_entry(file_id)
        cache_available = True
    except Exception as error:
        # If Firestore is down we still analyse, we just cannot cache
        print(f"Cache unavailable: {error}")
        entry = None
        cache_available = False

    if entry:
        # 2a. Cache hit: no analysis needed
        cached = True
        entry = record_hit(file_id, uploaded.filename, typed, entry)
        results = from_firestore(entry["results"])
    else:
        # 2b. Cache miss: analyse and save
        cached = False
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return {"error": "File is not valid UTF-8 text."}, 400

        # Title and author from the file itself (Project Gutenberg books only);
        # anything the user typed takes priority
        metadata, sources = merge_details(detect_details(text), typed)

        sentences = prepare(text)
        results = analyse_everything(sentences)
        analysis_seconds = time.perf_counter() - start

        if cache_available:
            saved = save_entry(file_id, uploaded.filename, len(data), results,
                               text_stats(sentences), metadata, sources, analysis_seconds)
            # None means the same file was cached a moment ago by a parallel request
            entry = saved or get_entry(file_id)

    seconds = time.perf_counter() - start
    if cache_available:
        log_request(file_id, uploaded.filename, len(data), cached, seconds, requested, typed, batch)

    # Return only what was asked for, and only the top 50 words
    returned = {name: results[name] for name in requested}
    if "word_frequency" in returned:
        returned["word_frequency"] = returned["word_frequency"][:RETURNED_TOP_WORDS]

    response = {
        "filename": uploaded.filename,
        "hash": file_id,
        "cached": cached,
        "seconds": seconds,
        "analyses_run": requested,
        "results": returned,
    }
    if entry:
        response["catalogue"] = catalogue_card(entry)
    return response