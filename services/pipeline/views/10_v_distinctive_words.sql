-- Words that define each author (TF-IDF, with authors as the "documents"):
--   tf  = share of the author's words that are this word
--   idf = ln(number of authors / authors who use this word)
-- A word scores high when one author uses it a lot and others rarely do.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_distinctive_words` AS
WITH author_words AS (
  SELECT b.author_name, w.word, SUM(w.occurrences) AS occurrences
  FROM `{project}.{dataset}.book_words` AS w
  JOIN `{project}.{dataset}.v_books` AS b ON b.file_hash = w.file_hash
  WHERE b.author_name != 'Unknown'
  GROUP BY b.author_name, w.word
),
author_totals AS (
  SELECT author_name, SUM(occurrences) AS total FROM author_words GROUP BY author_name
),
word_spread AS (
  SELECT word, COUNT(*) AS authors FROM author_words GROUP BY word
),
author_count AS (
  SELECT COUNT(DISTINCT author_name) AS authors FROM author_words
),
scored AS (
  SELECT
    aw.author_name,
    aw.word,
    aw.occurrences,
    SAFE_DIVIDE(aw.occurrences, t.total) * LN(n.authors / s.authors) AS tf_idf
  FROM author_words AS aw
  JOIN author_totals AS t ON t.author_name = aw.author_name
  JOIN word_spread AS s ON s.word = aw.word
  CROSS JOIN author_count AS n
)
SELECT
  author_name,
  word,
  occurrences,
  tf_idf,
  ROW_NUMBER() OVER (PARTITION BY author_name ORDER BY tf_idf DESC) AS word_rank
FROM scored
WHERE tf_idf > 0
QUALIFY word_rank <= 8;
