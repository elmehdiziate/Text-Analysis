-- The catalogue at a glance: requests, cache hits and the analysis time the cache saved.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_cache_summary` AS
SELECT
  (SELECT COUNT(*) FROM `{project}.{dataset}.v_books`) AS books,
  COUNT(*) AS requests,
  COUNTIF(r.cached) AS cache_hits,
  COUNTIF(NOT r.cached) AS analysed,
  SAFE_DIVIDE(COUNTIF(r.cached), COUNT(*)) AS hit_rate,
  -- time each cache hit avoided: the original analysis time minus the time the hit took
  SUM(IF(r.cached, GREATEST(b.analysis_seconds - r.seconds, 0), 0)) AS seconds_saved
FROM `{project}.{dataset}.v_requests` AS r
LEFT JOIN `{project}.{dataset}.books` AS b
  ON b.file_hash = r.file_hash;
