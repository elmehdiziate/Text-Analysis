import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import requests
import google.auth.transport.requests
import google.oauth2.id_token


# Where the analyser lives 
ANALYSER_URL = os.environ.get("ANALYSER_URL", "http://localhost:8080")

# Same as the analyser's --max-instances
MAX_PARALLEL = 15

# Seconds to wait for one file (cold starts on big books can be slow)
REQUEST_TIMEOUT = 120

ANALYSES = ["word_frequency", "sentence_starts", "sentence_lengths"]


def get_token():
    # Analyser running on this laptop: no token needed
    if ANALYSER_URL.startswith("http://localhost"):
        return None
    # Laptop calling the cloud analyser: token pasted from gcloud
    if os.environ.get("ANALYSER_TOKEN"):
        return os.environ["ANALYSER_TOKEN"]
    # On Cloud Run: the web app's service account gives us a token
    auth_request = google.auth.transport.requests.Request()
    return google.oauth2.id_token.fetch_id_token(auth_request, ANALYSER_URL)


def analyse_one(book, analyses, token, batch):
    filename, data, metadata = book
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    # The analyses, the book's catalogue details and the batch it belongs to
    form = {
        "analyses": ",".join(analyses),
        "batch_id": batch["id"],
        "batch_size": str(batch["size"]),
        "source": "webapp",
        **metadata,
    }

    start = time.perf_counter()
    started_at = start - batch["start"]   # seconds after the batch began (for the timeline)
    try:
        response = requests.post(
            ANALYSER_URL,
            files={"file": (filename, data)},
            data=form,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException:
        seconds = time.perf_counter() - start
        return {"filename": filename, "ok": False, "seconds": seconds, "started_at": started_at,
                "size_bytes": len(data), "error": "Could not reach the analyser."}
    seconds = time.perf_counter() - start

    # One bad file only fails itself, never the whole batch
    if response.status_code != 200:
        try:
            error = response.json().get("error")
        except ValueError:
            error = None
        return {"filename": filename, "ok": False, "seconds": seconds, "started_at": started_at,
                "size_bytes": len(data), "error": error or f"Analyser returned status {response.status_code}."}

    body = response.json()
    return {
        "filename": filename,
        "ok": True,
        "seconds": seconds,
        "started_at": started_at,
        "size_bytes": len(data),
        "results": body["results"],
        "cached": body.get("cached"),
        "hash": body.get("hash"),
        "catalogue": body.get("catalogue"),   # the book's library card (A4)
    }


def analyse_batch(books, analyses):
    # books is a list of (filename, bytes, metadata)
    token = get_token()   # one token for the whole batch
    start = time.perf_counter()
    batch = {"id": uuid.uuid4().hex, "size": len(books), "start": start}

    workers = min(MAX_PARALLEL, len(books))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # every file is sent at the same time; map keeps the upload order
        results = list(pool.map(lambda b: analyse_one(b, analyses, token, batch), books))

    wall_seconds = time.perf_counter() - start
    sum_seconds = sum(r["seconds"] for r in results)
    return {
        "batch_id": batch["id"],
        "results": results,
        "wall_seconds": wall_seconds,
        "sum_seconds": sum_seconds,
        "speedup": sum_seconds / wall_seconds,
        "parallel": workers,
    }