terraform {
  required_version = ">= 1.5"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.12"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.6"
    }
  }
  # State stays on this laptop (the brief does not ask for remote state)
}

provider "google" {
  project = var.project_id
  region  = var.region
}
