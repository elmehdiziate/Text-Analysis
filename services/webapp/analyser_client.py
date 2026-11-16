import os
import time
from concurrent.futures import ThreadPoolExecutor

import requests
import google.auth.transport.requests
import google.oauth2.id_token


# Where the analyser lives
ANALYSER_URL = os.environ.get("ANALYSER_URL", "http://localhost:8080")


MAX_PARALLEL = 15

# Seconds to wait for one file 
REQUEST_TIMEOUT = 120

ANALYSES = ["word_frequency", "sentence_starts", "sentence_lengths"]


def get_token():
    if ANALYSER_URL.startswith("http://localhost"):
        return None
    if os.environ.get("ANALYSER_TOKEN"):
        return os.environ["ANALYSER_TOKEN"]
    auth_request = google.auth.transport.requests.Request()
    return google.oauth2.id_token.fetch_id_token(auth_request, ANALYSER_URL)


def analyse_one(filename, data, analyses, token, batch_start):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    start = time.perf_counter()
    started_at = start - batch_start   
    try:
        response = requests.post(
            ANALYSER_URL,
            files={"file": (filename, data)},
            data={"analyses": ",".join(analyses)},
            headers=headers,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException:
        seconds = time.perf_counter() - start
        return {"filename": filename, "ok": False, "seconds": seconds, "started_at": started_at,
                "size_bytes": len(data), "error": "Could not reach the analyser."}
    seconds = time.perf_counter() - start

    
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
        "cached": body.get("cached"),   # filled in by the analyser in A4
    }


def analyse_batch(files, analyses):
    token = get_token()   # one token for the whole batch
    start = time.perf_counter()

    workers = min(MAX_PARALLEL, len(files))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # every file is sent at the same time; map keeps the upload order
        results = list(pool.map(lambda f: analyse_one(f[0], f[1], analyses, token, start), files))

    wall_seconds = time.perf_counter() - start
    sum_seconds = sum(r["seconds"] for r in results)
    return {
        "results": results,
        "wall_seconds": wall_seconds,
        "sum_seconds": sum_seconds,
        "speedup": sum_seconds / wall_seconds,
        "parallel": workers,
    }