-- Different spellings of the same author, mapped to one name.
-- Kept as a view so the list lives in the repository and is deployed with the code.
CREATE OR REPLACE VIEW `{project}.{dataset}.author_aliases` AS
SELECT alias, canonical
FROM UNNEST([
  STRUCT('A. Conan Doyle' AS alias, 'Arthur Conan Doyle' AS canonical)
]);
