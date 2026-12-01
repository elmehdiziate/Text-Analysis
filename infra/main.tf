locals {
  services = "${path.root}/../services"

  apis = [
    "run.googleapis.com",
    "cloudfunctions.googleapis.com",
    "cloudbuild.googleapis.com",
    "artifactregistry.googleapis.com",
    "firestore.googleapis.com",
    "bigquery.googleapis.com",
    "cloudscheduler.googleapis.com",
    "monitoring.googleapis.com",
    "logging.googleapis.com",
    "iam.googleapis.com",
    "storage.googleapis.com",
    "billingbudgets.googleapis.com",
  ]
}

data "google_project" "this" {}

# APIs

resource "google_project_service" "apis" {
  for_each = toset(local.apis)
  service  = each.value

  disable_on_destroy = false
}

# Cloud Build runs as the default compute account in new projects and needs
# permission to build function and web app images
resource "google_project_iam_member" "build" {
  project = var.project_id
  role    = "roles/cloudbuild.builds.builder"
  member  = "serviceAccount:${data.google_project.this.number}-compute@developer.gserviceaccount.com"

  depends_on = [google_project_service.apis]
}

# database 

resource "google_firestore_database" "cache" {
  name        = "(default)"
  location_id = var.region
  type        = "FIRESTORE_NATIVE"

  # Allow terraform destroy to remove it
  deletion_policy         = "DELETE"
  delete_protection_state = "DELETE_PROTECTION_DISABLED"

  depends_on = [google_project_service.apis]
}

# one service account per service (least privilege)

resource "google_service_account" "sa" {
  for_each = {
    analyser  = "Text analyser: reads and writes the Firestore cache"
    webapp    = "Web app: calls the analyser, reads the warehouse"
    pipeline  = "Pipeline: reads Firestore, writes BigQuery"
    scheduler = "Cloud Scheduler: may only call the pipeline"
  }
  account_id   = "${each.key}-sa"
  display_name = each.value

  depends_on = [google_project_service.apis]
}

locals {
  member = { for k, sa in google_service_account.sa : k => "serviceAccount:${sa.email}" }
}

# Project-level roles; dataset and service roles are granted inside the modules
resource "google_project_iam_member" "roles" {
  for_each = {
    "analyser-firestore" = { who = "analyser", role = "roles/datastore.user" }
    "pipeline-firestore" = { who = "pipeline", role = "roles/datastore.viewer" }
    "pipeline-jobs"      = { who = "pipeline", role = "roles/bigquery.jobUser" }
    "webapp-jobs"        = { who = "webapp", role = "roles/bigquery.jobUser" }
  }
  project = var.project_id
  role    = each.value.role
  member  = local.member[each.value.who]
}

#  storage for function source code 

resource "google_storage_bucket" "sources" {
  name                        = "${var.project_id}-function-sources"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = true

  depends_on = [google_project_service.apis]
}

#  services  

module "analyser" {
  source = "./modules/function"

  name                  = "text-analyser"
  region                = var.region
  source_dir            = "${local.services}/text-analyser"
  entry_point           = "analyse"
  bucket                = google_storage_bucket.sources.name
  service_account_email = google_service_account.sa["analyser"].email
  max_instances         = var.analyser_max_instances
  memory                = "512Mi"
  timeout_seconds       = 120
  invokers              = [local.member["webapp"]]

  depends_on = [google_project_iam_member.build, google_firestore_database.cache]
}

module "pipeline" {
  source = "./modules/function"

  name                  = "pipeline"
  region                = var.region
  source_dir            = "${local.services}/pipeline"
  entry_point           = "run_pipeline"
  bucket                = google_storage_bucket.sources.name
  service_account_email = google_service_account.sa["pipeline"].email
  max_instances         = 1 # runs must never overlap
  memory                = "512Mi"
  timeout_seconds       = 300
  environment           = { BQ_DATASET = var.dataset_id }
  invokers              = [local.member["scheduler"]]

  depends_on = [google_project_iam_member.build, module.warehouse, module.analyser]
}

module "webapp" {
  source = "./modules/webapp"

  project_id            = var.project_id
  region                = var.region
  source_dir            = "${local.services}/webapp"
  service_account_email = google_service_account.sa["webapp"].email
  environment = {
    ANALYSER_URL = module.analyser.url
    BQ_DATASET   = var.dataset_id
  }

  depends_on = [google_project_iam_member.build]
}

#   warehouse, schedule and alerting  

module "warehouse" {
  source = "./modules/warehouse"

  project_id = var.project_id
  region     = var.region
  dataset_id = var.dataset_id
  schema_dir = "${local.services}/pipeline/schemas"
  views_dir  = "${local.services}/pipeline/views"
  writers    = [local.member["pipeline"]]
  readers    = [local.member["webapp"]]

  depends_on = [google_project_service.apis]
}

module "scheduler" {
  source = "./modules/scheduler"

  region                = var.region
  schedule              = var.pipeline_schedule
  target_url            = module.pipeline.url
  service_account_email = google_service_account.sa["scheduler"].email

  depends_on = [google_project_service.apis]
}

module "monitoring" {
  source = "./modules/monitoring"

  project_id       = var.project_id
  alert_email      = var.alert_email
  pipeline_service = module.pipeline.service_name
  billing_account  = var.billing_account
  monthly_budget   = var.monthly_budget

  depends_on = [google_project_service.apis]
}
