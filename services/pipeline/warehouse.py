import json
import os
from datetime import timedelta
from pathlib import Path

from google.cloud import bigquery


DATASET = os.environ.get("BQ_DATASET", "shelfmark")
LOCATION = "europe-west2"
SCHEMAS = Path(__file__).parent / "schemas"

# How each table is matched during MERGE: rows with the same key are the same record
KEYS = {
    "books": ["file_hash"],
    "book_words": ["file_hash", "rank"],
    "book_openers": ["file_hash", "rank"],
    "book_length_buckets": ["file_hash", "bucket_order"],
    "requests": ["request_id"],
}

_client = None


def get_client():
    global _client
    if _client is None:
        _client = bigquery.Client(location=LOCATION)
    return _client


def table_id(name):
    return f"{get_client().project}.{DATASET}.{name}"


def load_schema(name):
    columns = json.loads((SCHEMAS / f"{name}.json").read_text())
    return [bigquery.SchemaField.from_api_repr(c) for c in columns]


def read_watermark():
    # The end of the window copied by the last successful run (None before the first run)
    sql = f"SELECT MAX(watermark_to) AS mark FROM `{table_id('pipeline_runs')}` WHERE status = 'success'"
    rows = list(get_client().query(sql).result())
    return rows[0]["mark"] if rows else None


def load_staging(name, rows):
    # A load job is free (streaming inserts are not); WRITE_TRUNCATE replaces
    # whatever a previous run left in the staging table
    config = bigquery.LoadJobConfig(
        schema=load_schema(name),
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
    )
    job = get_client().load_table_from_json(rows, table_id(f"_staging_{name}"), job_config=config)
    job.result()


def merge(name, since=None):
    # Update rows that already exist, insert new ones. Running it twice changes nothing,
    # so a retried or repeated run can never create duplicates.
    keys = KEYS[name]
    columns = [field.name for field in load_schema(name)]
    on = " AND ".join(f"T.{k} = S.{k}" for k in keys)
    params = []
    if name == "requests" and since is not None:
        # Only look at recent partitions of the target, so the MERGE scans less data.
        # Safe: a request's timestamp never changes, so any copy of a row in this
        # window is always inside the partitions being scanned.
        on += " AND T.requested_at >= @since"
        params.append(bigquery.ScalarQueryParameter("since", "TIMESTAMP", since - timedelta(days=1)))

    sql = f"MERGE `{table_id(name)}` T USING `{table_id('_staging_' + name)}` S ON {on}\n"
    if name == "books":
        # Book rows change (counters, last_seen, filled-in metadata), so update them
        updates = ", ".join(f"{c} = S.{c}" for c in columns if c not in keys)
        sql += f"WHEN MATCHED THEN UPDATE SET {updates}\n"
    # Word, opener, bucket and request rows never change once written
    sql += "WHEN NOT MATCHED THEN INSERT ROW"

    job = get_client().query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params))
    job.result()
    return job.num_dml_affected_rows or 0


def drop_staging(name):
    get_client().delete_table(table_id(f"_staging_{name}"), not_found_ok=True)


def count_rows(name, until=None, time_column=None):
    # Used to reconcile the warehouse with Firestore
    sql = f"SELECT COUNT(*) AS n FROM `{table_id(name)}`"
    params = []
    if until is not None:
        sql += f" WHERE {time_column} <= @until"
        params.append(bigquery.ScalarQueryParameter("until", "TIMESTAMP", until))
    rows = list(get_client().query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result())
    return rows[0]["n"]


def record_run(run):
    # One row in pipeline_runs per run, added with a (free) load job
    config = bigquery.LoadJobConfig(
        schema=load_schema("pipeline_runs"),
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
    )
    get_client().load_table_from_json([run], table_id("pipeline_runs"), job_config=config).result()
