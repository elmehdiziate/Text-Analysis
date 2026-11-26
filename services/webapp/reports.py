import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from google.cloud import bigquery

from compare import SPINE_COLOURS


# Reads the library insights from the BigQuery views (created by services/pipeline/create_views.py)

DATASET = os.environ.get("BQ_DATASET", "shelfmark")
LOCATION = "europe-west2"

# A query that would scan more than this fails instead of running up a bill
MAX_BYTES_BILLED = 100 * 1024 * 1024

# The warehouse only changes once an hour, so results are reused for 5 minutes
CACHE_SECONDS = 300
ACTIVITY_DAYS = 14

QUERIES = {
    "library": """
        SELECT s.books, s.requests, s.hit_rate, s.seconds_saved, t.words, t.authors,
               CURRENT_DATE('Europe/London') AS today
        FROM `{d}.v_cache_summary` AS s
        CROSS JOIN (SELECT SUM(word_count) AS words,
                           COUNT(DISTINCT IF(author_name = 'Unknown', NULL, author_name)) AS authors
                    FROM `{d}.v_books`) AS t""",
    # UK local time, so the page shows the time a reader in London would expect
    "refreshed": "SELECT DATETIME(last_success_at, 'Europe/London') AS refreshed FROM `{d}.v_pipeline_status`",
    "authors": """
        SELECT author_name, books, mean_sentence_length, richness
        FROM `{d}.v_author_style`
        WHERE author_name != 'Unknown'
        ORDER BY mean_sentence_length DESC
        LIMIT 12""",
    "distinctive": """
        SELECT author_name, word
        FROM `{d}.v_distinctive_words`
        ORDER BY author_name, word_rank""",
    "similar": """
        SELECT book_title, other_title, similarity
        FROM `{d}.v_similar_books`
        WHERE match_rank = 1
        ORDER BY similarity DESC
        LIMIT 12""",
    "decades": """
        SELECT decade, books, mean_sentence_length, titles
        FROM `{d}.v_decade_style`
        ORDER BY decade""",
    "openers": """
        SELECT word, occurrences
        FROM `{d}.v_corpus_openers`
        ORDER BY occurrences DESC
        LIMIT 10""",
    "activity": """
        SELECT request_date, analysed, from_cache
        FROM `{d}.v_daily_activity`
        WHERE request_date > DATE_SUB(CURRENT_DATE('Europe/London'), INTERVAL {days} DAY)""",
}

_client = None
_cache = {"at": 0, "report": None}


def get_client():
    global _client
    if _client is None:
        _client = bigquery.Client(location=LOCATION)
    return _client


def run_query(name):
    sql = QUERIES[name].format(d=DATASET, days=ACTIVITY_DAYS)
    config = bigquery.QueryJobConfig(maximum_bytes_billed=MAX_BYTES_BILLED)
    job = get_client().query(sql, job_config=config)
    rows = [dict(row) for row in job.result()]
    return name, rows, job.total_bytes_processed or 0


def run_all():
    # The queries do not depend on each other, so they run at the same time
    with ThreadPoolExecutor(max_workers=len(QUERIES)) as pool:
        results = list(pool.map(run_query, QUERIES))
    rows = {name: r for name, r, _ in results}
    scanned = sum(b for _, _, b in results)
    return rows, scanned


def widths(values):
    # Bar widths as a percentage of the largest value
    largest = max(values, default=0) or 1
    return [round(100 * v / largest, 1) for v in values]


def author_rows(rows):
    for i, (row, width) in enumerate(zip(rows, widths([r["mean_sentence_length"] for r in rows]))):
        row["width"] = width
        row["colour"] = SPINE_COLOURS[i % len(SPINE_COLOURS)]
    return rows


def word_cards(rows):
    # [{author, word}, ...] -> [{"author": ..., "words": [...]}, ...]
    cards = {}
    for row in rows:
        cards.setdefault(row["author_name"], []).append(row["word"])
    return [{"author": a, "words": w} for a, w in cards.items()]


def activity_days(rows, today):
    # One entry per day, including days with no submissions
    by_day = {r["request_date"]: r for r in rows}
    days = [today - timedelta(days=n) for n in range(ACTIVITY_DAYS - 1, -1, -1)]
    largest = max((r["analysed"] + r["from_cache"] for r in rows), default=0) or 1
    result = []
    for day in days:
        row = by_day.get(day, {"analysed": 0, "from_cache": 0})
        result.append({
            "day": day,
            "analysed": row["analysed"],
            "from_cache": row["from_cache"],
            "analysed_height": round(100 * row["analysed"] / largest, 1),
            "cache_height": round(100 * row["from_cache"] / largest, 1),
        })
    return result


def build_report(rows, scanned):
    library = rows["library"][0]
    refreshed = rows["refreshed"][0]["refreshed"] if rows["refreshed"] else None

    similar = rows["similar"]
    for row, width in zip(similar, widths([r["similarity"] for r in similar])):
        row["width"] = width

    decades = rows["decades"]
    for row, width in zip(decades, widths([r["mean_sentence_length"] for r in decades])):
        row["width"] = width

    return {
        "library": library,
        "refreshed": refreshed,
        "authors": author_rows(rows["authors"]),
        "cards": word_cards(rows["distinctive"]),
        "similar": similar,
        "decades": decades,
        "openers": rows["openers"],
        "activity": activity_days(rows["activity"], library["today"]),
        "queries": len(QUERIES),
        "megabytes": scanned / 1024 / 1024,
    }


def library_report():
    # Reuse the last report for a few minutes instead of querying BigQuery on every visit
    if _cache["report"] and time.time() - _cache["at"] < CACHE_SECONDS:
        return _cache["report"]
    rows, scanned = run_all()
    report = build_report(rows, scanned)
    _cache.update(at=time.time(), report=report)
    return report
