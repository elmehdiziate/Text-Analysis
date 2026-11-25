-- Every book that a real user submitted, with cleaned-up reporting fields.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_books` AS
SELECT
  b.*,
  COALESCE(a.canonical, b.author, 'Unknown') AS author_name,
  COALESCE(b.genre, 'Unknown') AS genre_name,
  IF(b.year IS NULL, NULL, DIV(b.year, 10) * 10) AS decade,
  -- Guiraud's index: different words / square root of total words.
  -- Fairer than a plain word count, which always favours longer books.
  SAFE_DIVIDE(b.unique_words, SQRT(b.word_count)) AS richness
FROM `{project}.{dataset}.books` AS b
LEFT JOIN `{project}.{dataset}.author_aliases` AS a
  ON a.alias = b.author
WHERE b.file_hash IN (
  SELECT file_hash FROM `{project}.{dataset}.v_requests`
);
