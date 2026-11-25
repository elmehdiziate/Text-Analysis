-- Pipeline health: the latest run, plus runs and failures in the last 24 hours.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_pipeline_status` AS
WITH latest AS (
  SELECT *
  FROM `{project}.{dataset}.pipeline_runs`
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (ORDER BY started_at DESC) = 1
)
SELECT
  l.started_at AS last_run_at,
  l.trigger AS last_trigger,
  l.status AS last_status,
  l.books_loaded AS last_books_loaded,
  l.requests_loaded AS last_requests_loaded,
  l.checks_passed AS last_checks_passed,
  (SELECT MAX(started_at) FROM `{project}.{dataset}.pipeline_runs` WHERE status = 'success') AS last_success_at,
  (SELECT COUNT(*) FROM `{project}.{dataset}.pipeline_runs`
     WHERE started_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)) AS runs_24h,
  (SELECT COUNTIF(status != 'success') FROM `{project}.{dataset}.pipeline_runs`
     WHERE started_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)) AS failures_24h
FROM latest AS l;
