# The Flask web app: a container built from the Dockerfile with Cloud Build,
# stored in Artifact Registry and run on Cloud Run. It is the only public service.

locals {
  # Every source file except local clutter; any change gives a new hash, so a new image
  files = [for f in fileset(var.source_dir, "**") : f
  if !startswith(f, "venv/") && !startswith(f, ".venv/") && !startswith(f, "tests/") && !startswith(f, ".pytest_cache/") && !strcontains(f, "__pycache__")]
  source_hash = substr(sha1(join("", [for f in local.files : filesha1("${var.source_dir}/${f}")])), 0, 12)
  image       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}/webapp:${local.source_hash}"
}

resource "google_artifact_registry_repository" "images" {
  repository_id = "shelfmark"
  location      = var.region
  format        = "DOCKER"
  description   = "Container images for Shelfmark"
}

# Terraform cannot build images itself, so it asks Cloud Build to,
# and only when the source has changed
resource "terraform_data" "build" {
  triggers_replace = local.image

  provisioner "local-exec" {
    working_dir = var.source_dir
    command     = "gcloud builds submit --tag ${local.image} --project ${var.project_id} --quiet ."
  }
}

resource "google_cloud_run_v2_service" "webapp" {
  name     = "webapp"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  # Allow terraform destroy to remove it
  deletion_protection = false

  template {
    service_account                  = var.service_account_email
    timeout                          = "120s"
    max_instance_request_concurrency = 8 # matches Gunicorn's 8 threads

    scaling {
      min_instance_count = 0 # scale to zero when nobody is using it
      max_instance_count = var.max_instances
    }

    containers {
      image = local.image

      resources {
        limits = { cpu = "1", memory = "512Mi" }
      }

      dynamic "env" {
        for_each = var.environment
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }

  depends_on = [terraform_data.build]
}

# Anyone may open the web app; everything behind it stays private
resource "google_cloud_run_v2_service_iam_member" "public" {
  name     = google_cloud_run_v2_service.webapp.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}
