output "dataset_id" {
  value = google_bigquery_dataset.warehouse.dataset_id
}

output "views" {
  value = keys(local.view_files)
}
