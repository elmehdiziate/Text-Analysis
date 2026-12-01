# A private Cloud Run function built from a local folder.
# Used twice: for the text analyser and for the pipeline.

data "archive_file" "source" {
  type        = "zip"
  source_dir  = var.source_dir
  output_path = "${path.root}/.build/${var.name}.zip"
  excludes    = ["tests", "venv", ".venv", "__pycache__", ".pytest_cache", ".env"]
}

# The zip's hash is in the object name, so changed code means a new object and a redeploy
resource "google_storage_bucket_object" "source" {
  name   = "${var.name}/${data.archive_file.source.output_md5}.zip"
  bucket = var.bucket
  source = data.archive_file.source.output_path
}

resource "google_cloudfunctions2_function" "this" {
  name     = var.name
  location = var.region

  build_config {
    runtime     = var.runtime
    entry_point = var.entry_point
    source {
      storage_source {
        bucket = var.bucket
        object = google_storage_bucket_object.source.name
      }
    }
  }

  service_config {
    service_account_email            = var.service_account_email
    max_instance_count               = var.max_instances
    max_instance_request_concurrency = 1 # one request per instance
    available_memory                 = var.memory
    timeout_seconds                  = var.timeout_seconds
    environment_variables            = var.environment
    ingress_settings                 = "ALLOW_ALL"
    all_traffic_on_latest_revision   = true
  }
}

# Only the listed accounts may call it; there is no allUsers binding
resource "google_cloud_run_v2_service_iam_member" "invoker" {
  for_each = toset(var.invokers)

  name     = google_cloudfunctions2_function.this.service_config[0].service
  location = var.region
  role     = "roles/run.invoker"
  member   = each.value
}
