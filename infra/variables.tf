variable "project_id" {
  description = "Google Cloud project to deploy into"
  type        = string
}

variable "region" {
  description = "Region for every regional resource"
  type        = string
  default     = "europe-west2"
}

variable "dataset_id" {
  description = "BigQuery dataset for the warehouse"
  type        = string
  default     = "shelfmark"
}

variable "pipeline_schedule" {
  description = "When the pipeline runs (cron, UK time)"
  type        = string
  default     = "0 * * * *"
}

variable "analyser_max_instances" {
  description = "Most analyser instances at once (one file per instance)"
  type        = number
  default     = 15
}

variable "alert_email" {
  description = "Where pipeline failure alerts are sent"
  type        = string
}

variable "billing_account" {
  description = "Billing account ID for the budget alert (leave empty to skip the budget)"
  type        = string
  default     = ""
}

variable "monthly_budget" {
  description = "Monthly budget in the billing account currency; emails at 50%, 90% and 100%"
  type        = number
  default     = 10
}
