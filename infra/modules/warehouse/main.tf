# The BigQuery warehouse: dataset, tables and the reporting views.
# Table schemas and view SQL are read from the pipeline's own files,
# so the code and the infrastructure can never disagree.

locals {
  tables = ["books", "book_words", "book_openers", "book_length_buckets", "requests", "pipeline_runs"]

  # Time-ordered tables are split by day, so queries over recent days scan less
  partition_by = {
    requests      = "requested_at"
    pipeline_runs = "started_at"
  }

  # views/NN_name.sql -> { name = file }
  view_files = { for f in fileset(var.views_dir, "*.sql") : trimsuffix(substr(f, 3, -1), ".sql") => f }

  # Each .sql file is a full CREATE OR REPLACE VIEW statement for create_views.py;
  # Terraform only needs the SELECT, with the placeholders filled in
  view_sql = { for name, f in local.view_files : name => replace(replace(
    trimsuffix(trimspace(replace(file("${var.views_dir}/${f}"), "/(?s)^.*?CREATE OR REPLACE VIEW[^\\n]*\\n/", "")), ";"),
  "{project}", var.project_id), "{dataset}", var.dataset_id) }

  # Views read other views, so they are created in layers
  layer1 = ["author_aliases", "v_requests", "v_pipeline_status"]
  layer2 = ["v_books", "v_daily_activity"]
  layer3 = [for name in keys(local.view_files) : name if !contains(concat(local.layer1, local.layer2), name)]
}

resource "google_bigquery_dataset" "warehouse" {
  dataset_id  = var.dataset_id
  location    = var.region
  description = "Shelfmark analysis warehouse, loaded hourly from Firestore"

  # Allow terraform destroy to remove it with its tables
  delete_contents_on_destroy = true
}

resource "google_bigquery_table" "tables" {
  for_each = toset(local.tables)

  dataset_id          = google_bigquery_dataset.warehouse.dataset_id
  table_id            = each.key
  schema              = file("${var.schema_dir}/${each.key}.json")
  deletion_protection = false

  dynamic "time_partitioning" {
    for_each = contains(keys(local.partition_by), each.key) ? [local.partition_by[each.key]] : []
    content {
      type  = "DAY"
      field = time_partitioning.value
    }
  }
}

resource "google_bigquery_table" "views_1" {
  for_each = toset(local.layer1)

  dataset_id          = google_bigquery_dataset.warehouse.dataset_id
  table_id            = each.key
  deletion_protection = false
  view {
    query          = local.view_sql[each.key]
    use_legacy_sql = false
  }
  depends_on = [google_bigquery_table.tables]
}

resource "google_bigquery_table" "views_2" {
  for_each = toset(local.layer2)

  dataset_id          = google_bigquery_dataset.warehouse.dataset_id
  table_id            = each.key
  deletion_protection = false
  view {
    query          = local.view_sql[each.key]
    use_legacy_sql = false
  }
  depends_on = [google_bigquery_table.views_1]
}

resource "google_bigquery_table" "views_3" {
  for_each = toset(local.layer3)

  dataset_id          = google_bigquery_dataset.warehouse.dataset_id
  table_id            = each.key
  deletion_protection = false
  view {
    query          = local.view_sql[each.key]
    use_legacy_sql = false
  }
  depends_on = [google_bigquery_table.views_2]
}

# Access is granted on this dataset only, never on the whole project
resource "google_bigquery_dataset_iam_member" "writers" {
  for_each   = toset(var.writers)
  dataset_id = google_bigquery_dataset.warehouse.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = each.value
}

resource "google_bigquery_dataset_iam_member" "readers" {
  for_each   = toset(var.readers)
  dataset_id = google_bigquery_dataset.warehouse.dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = each.value
}
