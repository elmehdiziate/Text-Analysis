-- Writing style per decade of first publication (books with a known year only).
CREATE OR REPLACE VIEW `{project}.{dataset}.v_decade_style` AS
SELECT
  decade,
  COUNT(*) AS books,
  SAFE_DIVIDE(SUM(mean_sentence_length * sentence_count), SUM(sentence_count)) AS mean_sentence_length,
  AVG(richness) AS richness,
  STRING_AGG(title, ', ' ORDER BY year) AS titles
FROM `{project}.{dataset}.v_books`
WHERE decade IS NOT NULL
GROUP BY decade;
