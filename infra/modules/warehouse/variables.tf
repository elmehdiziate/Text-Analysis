variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "dataset_id" {
  type = string
}

variable "schema_dir" {
  description = "Folder of <table>.json schema files (shared with the pipeline code)"
  type        = string
}

variable "views_dir" {
  description = "Folder of NN_<view>.sql files (shared with create_views.py)"
  type        = string
}

variable "writers" {
  description = "Members that load data (Data Editor on this dataset only)"
  type        = list(string)
  default     = []
}

variable "readers" {
  description = "Members that only read (Data Viewer on this dataset only)"
  type        = list(string)
  default     = []
}
