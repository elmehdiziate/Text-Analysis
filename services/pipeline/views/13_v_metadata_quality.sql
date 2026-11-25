-- How complete the catalogue details are, and where they came from.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_metadata_quality` AS
SELECT
  COUNT(*) AS books,
  SAFE_DIVIDE(COUNTIF(author IS NOT NULL), COUNT(*)) AS author_known,
  SAFE_DIVIDE(COUNTIF(year IS NOT NULL), COUNT(*)) AS year_known,
  SAFE_DIVIDE(COUNTIF(genre IS NOT NULL), COUNT(*)) AS genre_known,
  SAFE_DIVIDE(COUNTIF(author_source = 'file'), COUNTIF(author IS NOT NULL)) AS author_from_file,
  SAFE_DIVIDE(COUNTIF(title_source = 'file'), COUNTIF(title IS NOT NULL)) AS title_from_file
FROM `{project}.{dataset}.v_books`;
