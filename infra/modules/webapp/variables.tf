variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "source_dir" {
  description = "Folder with the Dockerfile"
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
  type    = number
  default = 3
}
