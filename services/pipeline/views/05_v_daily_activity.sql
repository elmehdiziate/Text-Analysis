-- Submissions per day, split into fresh analyses and cache hits.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_daily_activity` AS
SELECT
  request_date,
  COUNTIF(NOT cached) AS analysed,
  COUNTIF(cached) AS from_cache,
  COUNT(*) AS total
FROM `{project}.{dataset}.v_requests`
GROUP BY request_date;
