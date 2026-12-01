# Calls the private pipeline on a schedule with a signed OIDC token.
# The body marks the run as scheduled, so pipeline_runs can tell it from a manual run.

resource "google_cloud_scheduler_job" "pipeline" {
  name             = "pipeline-hourly"
  region           = var.region
  description      = "Copy new Firestore records into BigQuery"
  schedule         = var.schedule
  time_zone        = "Europe/London"
  attempt_deadline = "320s"

  retry_config {
    retry_count = 1
  }

  http_target {
    uri         = var.target_url
    http_method = "POST"
    headers     = { "Content-Type" = "application/json" }
    body        = base64encode(jsonencode({ trigger = "scheduled" }))

    oidc_token {
      service_account_email = var.service_account_email
      audience              = var.target_url
    }
  }
}
