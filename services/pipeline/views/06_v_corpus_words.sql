-- The library's vocabulary: each word's total across all books (from each book's top 200).
CREATE OR REPLACE VIEW `{project}.{dataset}.v_corpus_words` AS
SELECT
  w.word,
  SUM(w.occurrences) AS occurrences,
  COUNT(DISTINCT w.file_hash) AS books
FROM `{project}.{dataset}.book_words` AS w
JOIN `{project}.{dataset}.v_books` AS b
  ON b.file_hash = w.file_hash
GROUP BY w.word;
