-- How alike two books are: cosine similarity of their word profiles.
-- Each word is weighted by its share of the book (tf) times how rare it is
-- across the library (idf), so words every book uses count for little.
-- 1 means the same vocabulary, 0 means no words in common.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_similar_books` AS
WITH words AS (
  SELECT w.file_hash, w.word, SAFE_DIVIDE(w.occurrences, b.word_count) AS tf
  FROM `{project}.{dataset}.book_words` AS w
  JOIN `{project}.{dataset}.v_books` AS b ON b.file_hash = w.file_hash
),
library AS (
  SELECT COUNT(DISTINCT file_hash) AS books FROM words
),
spread AS (
  SELECT word, COUNT(*) AS books FROM words GROUP BY word
),
profile AS (
  SELECT w.file_hash, w.word, w.tf * LN(l.books / s.books) AS share
  FROM words AS w
  JOIN spread AS s ON s.word = w.word
  CROSS JOIN library AS l
),
lengths AS (
  SELECT file_hash, SQRT(SUM(share * share)) AS norm FROM profile GROUP BY file_hash
),
pairs AS (
  SELECT a.file_hash AS book, b.file_hash AS other, SUM(a.share * b.share) AS dot
  FROM profile AS a
  JOIN profile AS b ON b.word = a.word AND b.file_hash != a.file_hash
  GROUP BY a.file_hash, b.file_hash
),
scored AS (
  SELECT p.book, p.other, SAFE_DIVIDE(p.dot, la.norm * lb.norm) AS similarity
  FROM pairs AS p
  JOIN lengths AS la ON la.file_hash = p.book
  JOIN lengths AS lb ON lb.file_hash = p.other
)
SELECT
  s.book,
  bk.title AS book_title,
  s.other,
  ot.title AS other_title,
  s.similarity,
  ROW_NUMBER() OVER (PARTITION BY s.book ORDER BY s.similarity DESC) AS match_rank
FROM scored AS s
JOIN `{project}.{dataset}.v_books` AS bk ON bk.file_hash = s.book
JOIN `{project}.{dataset}.v_books` AS ot ON ot.file_hash = s.other
WHERE s.similarity IS NOT NULL
QUALIFY match_rank <= 3;
