variable "project_id" {
  type = string
}

variable "alert_email" {
  type = string
}

variable "pipeline_service" {
  description = "Cloud Run service name of the pipeline"
  type        = string
}

variable "billing_account" {
  description = "Empty to skip the budget"
  type        = string
  default     = ""
}

variable "monthly_budget" {
  type    = number
  default = 10
}
