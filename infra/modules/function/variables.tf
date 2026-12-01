variable "name" {
  type = string
}

variable "region" {
  type = string
}

variable "source_dir" {
  description = "Folder with main.py and requirements.txt"
  type        = string
}

variable "entry_point" {
  description = "Python function the framework calls"
  type        = string
}

variable "runtime" {
  type    = string
  default = "python312"
}

variable "bucket" {
  description = "Bucket that holds the zipped source"
  type        = string
}

variable "service_account_email" {
  type = string
}

variable "environment" {
  type    = map(string)
  default = {}
}

variable "max_instances" {
  type = number
}

variable "memory" {
  type    = string
  default = "512Mi"
}

variable "timeout_seconds" {
  type    = number
  default = 60
}

variable "invokers" {
  description = "Members allowed to call the function (it is never public)"
  type        = list(string)
  default     = []
}
