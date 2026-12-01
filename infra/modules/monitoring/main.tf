# Alerting: an email when a pipeline run or its scheduler fails,
# and (optionally) a budget that emails as spending grows.

resource "google_monitoring_notification_channel" "email" {
  display_name = "Pipeline alerts"
  type         = "email"
  labels       = { email_address = var.alert_email }
}

resource "google_monitoring_alert_policy" "pipeline_failure" {
  display_name = "Shelfmark pipeline failure"
  combiner     = "OR"
  severity     = "ERROR"

  conditions {
    display_name = "A pipeline run or its scheduler failed"
    condition_matched_log {
      filter = <<-EOT
        (resource.type="cloud_run_revision"
         AND resource.labels.service_name="${var.pipeline_service}"
         AND (textPayload:"Pipeline run failed" OR httpRequest.status>=500))
        OR
        (resource.type="cloud_scheduler_job" AND severity>=ERROR)
      EOT
    }
  }

  alert_strategy {
    notification_rate_limit {
      period = "300s" # at most one email every 5 minutes
    }
    auto_close = "1800s"
  }

  documentation {
    mime_type = "text/markdown"
    content   = "A pipeline run or its scheduler failed. Open Logs Explorer for the message, fix the cause, then run the pipeline manually. Use {\"full\": true} if data was missed."
  }

  notification_channels = [google_monitoring_notification_channel.email.id]
}

data "google_project" "this" {}

resource "google_billing_budget" "monthly" {
  count = var.billing_account == "" ? 0 : 1

  billing_account = var.billing_account
  display_name    = "Shelfmark monthly budget"

  budget_filter {
    projects = ["projects/${data.google_project.this.number}"]
  }

  amount {
    specified_amount {
      units = tostring(var.monthly_budget) # in the billing account's currency
    }
  }

  dynamic "threshold_rules" {
    for_each = [0.5, 0.9, 1.0]
    content {
      threshold_percent = threshold_rules.value
    }
  }
}
