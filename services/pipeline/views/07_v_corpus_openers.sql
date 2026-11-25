-- How sentences begin across the whole library.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_corpus_openers` AS
SELECT
  o.word,
  SUM(o.occurrences) AS occurrences,
  COUNT(DISTINCT o.file_hash) AS books
FROM `{project}.{dataset}.book_openers` AS o
JOIN `{project}.{dataset}.v_books` AS b
  ON b.file_hash = o.file_hash
GROUP BY o.word;
