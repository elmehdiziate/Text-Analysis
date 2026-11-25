-- Writing style per author. Sentence length is weighted by sentence count,
-- so a long novel counts more than a short story collection.
CREATE OR REPLACE VIEW `{project}.{dataset}.v_author_style` AS
SELECT
  author_name,
  COUNT(*) AS books,
  SUM(word_count) AS words,
  SAFE_DIVIDE(SUM(mean_sentence_length * sentence_count), SUM(sentence_count)) AS mean_sentence_length,
  AVG(median_sentence_length) AS median_sentence_length,
  AVG(richness) AS richness,
  AVG(avg_word_length) AS avg_word_length,
  MIN(year) AS first_year,
  MAX(year) AS last_year
FROM `{project}.{dataset}.v_books`
GROUP BY author_name;
