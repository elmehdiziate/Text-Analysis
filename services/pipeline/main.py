import uuid
from datetime import datetime, timedelta, timezone

import functions_framework
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

import warehouse
from transform import check_rows, transform


# Before the first run, everything since this moment is copied (a full first load)
BEGINNING = datetime(2000, 1, 1, tzinfo=timezone.utc)

# Records written in the last 2 minutes are left for the next run, in case a write
# that started before "now" is only committed a moment later
SAFETY_LAG = timedelta(minutes=2)

# Order matters: books first, then the tables that refer to them
TABLES = ["books", "book_words", "book_openers", "book_length_buckets", "requests"]

_db = None


def now():
    # One place to read the clock (tests replace it to simulate time passing)
    return datetime.now(timezone.utc)


def get_db():
    global _db
    if _db is None:
        _db = firestore.Client()
    return _db


def changed_books(since):
    # New books and books updated by a cache hit both move last_seen forward.
    # No upper limit: a book touched in the last minutes is simply merged again
    # next run, which is harmless because MERGE updates the same row.
    query = get_db().collection("analyses").where(filter=FieldFilter("last_seen", ">", since))
    return [(doc.id, doc.to_dict()) for doc in query.stream()]


def new_requests(since, until):
    # Requests are only ever added, so each run takes the window (since, until]
    query = (get_db().collection("requests")
             .where(filter=FieldFilter("timestamp", ">", since))
             .where(filter=FieldFilter("timestamp", "<=", until)))
    return [(doc.id, doc.to_dict()) for doc in query.stream()]


def firestore_count(collection, field, until):
    # Server-side count: Firestore does not send the documents, only the number
    query = get_db().collection(collection).where(filter=FieldFilter(field, "<=", until))
    return query.count(alias="n").get()[0][0].value


@functions_framework.http
def run_pipeline(request):
    body = request.get_json(silent=True) or {}
    started = now()
    run = {
        "run_id": uuid.uuid4().hex,
        # Cloud Scheduler sends {"trigger": "scheduled"}; anything else is a manual run
        "trigger": "scheduled" if body.get("trigger") == "scheduled" else "manual",
        # Normally incremental; {"full": true} copies everything again to repair gaps
        "mode": "full" if body.get("full") is True else "incremental",
        "started_at": started.isoformat(),
        "status": "failed",
        "books_loaded": 0, "new_books": 0, "requests_loaded": 0,
    }

    try:
        # 1. The window to copy: from the last successful run up to (now - safety lag)
        since = (warehouse.read_watermark() if run["mode"] == "incremental" else None) or BEGINNING
        until = started - SAFETY_LAG
        run["watermark_from"], run["watermark_to"] = since.isoformat(), until.isoformat()

        # 2. Extract only what changed in that window
        books = changed_books(since)
        requests_ = new_requests(since, until)

        # 3. Transform nested documents into flat rows, and check them before writing
        tables = transform(books, requests_)
        problems = check_rows(tables)
        if problems:
            raise ValueError("Data quality checks failed: " + "; ".join(problems[:5]))

        # 4. Load each table into staging, then MERGE into the real table
        books_before = warehouse.count_rows("books")
        for name in TABLES:
            if tables[name]:
                warehouse.load_staging(name, tables[name])
                affected = warehouse.merge(name, since)
                warehouse.drop_staging(name)
                if name == "books":
                    run["books_loaded"] = affected
                if name == "requests":
                    run["requests_loaded"] = affected

        # 5. Reconcile: everything Firestore holds up to the watermark must now be in BigQuery
        run["firestore_books"] = firestore_count("analyses", "first_seen", until)
        run["warehouse_books"] = warehouse.count_rows("books", until, "first_seen")
        run["new_books"] = warehouse.count_rows("books") - books_before
        firestore_requests = firestore_count("requests", "timestamp", until)
        warehouse_requests = warehouse.count_rows("requests", until, "requested_at")

        mismatches = []
        if run["firestore_books"] != run["warehouse_books"]:
            mismatches.append(f"books: Firestore {run['firestore_books']}, BigQuery {run['warehouse_books']}")
        if firestore_requests != warehouse_requests:
            mismatches.append(f"requests: Firestore {firestore_requests}, BigQuery {warehouse_requests}")
        run["checks_passed"] = not mismatches
        if mismatches:
            raise ValueError("Reconciliation failed: " + "; ".join(mismatches))

        run["status"] = "success"
        run["message"] = f"{len(books)} changed books, {len(requests_)} new requests"
    except Exception as error:
        # The watermark only moves on success, so a failed window is retried next time
        run["checks_passed"] = False
        run["message"] = str(error)[:1000]
        print(f"Pipeline run failed: {error}")
    finally:
        run["finished_at"] = now().isoformat()
        warehouse.record_run(run)

    # A failed run returns 500 so Cloud Scheduler marks it as failed (and alerts can fire)
    return run, (200 if run["status"] == "success" else 500)
