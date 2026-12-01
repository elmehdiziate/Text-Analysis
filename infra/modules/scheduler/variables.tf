variable "region" {
  type = string
}

variable "schedule" {
  type = string
}

variable "target_url" {
  description = "The pipeline's URL"
  type        = string
}

variable "service_account_email" {
  description = "Identity the scheduler signs its calls with"
  type        = string
}
