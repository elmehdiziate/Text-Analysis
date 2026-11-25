import sys
from pathlib import Path

from google.cloud import bigquery

from warehouse import DATASET, LOCATION


# Creates (or updates) every reporting view from the views/*.sql files.
# Files run in name order, so a view is created after the views it reads from.
# Usage:  python create_views.py          (creates the views)
#         python create_views.py --check  (dry run: validates only, costs nothing;
#                                          works once the views exist, as later views read earlier ones)

VIEWS = Path(__file__).parent / "views"


def main():
    check_only = "--check" in sys.argv
    client = bigquery.Client(location=LOCATION)
    config = bigquery.QueryJobConfig(dry_run=check_only, use_query_cache=False)

    for path in sorted(VIEWS.glob("*.sql")):
        sql = path.read_text().format(project=client.project, dataset=DATASET)
        job = client.query(sql, job_config=config)
        if not check_only:
            job.result()
        print(f"{'checked' if check_only else 'created'}  {path.stem}")


if __name__ == "__main__":
    main()
