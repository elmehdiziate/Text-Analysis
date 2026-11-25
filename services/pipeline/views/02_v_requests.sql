-- Every real submission (benchmark runs left out), with its UK calendar date.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_requests` AS
SELECT
  r.*,
  DATE(r.requested_at, 'Europe/London') AS request_date
FROM `{project}.{dataset}.requests` AS r
WHERE r.source != 'benchmark';
