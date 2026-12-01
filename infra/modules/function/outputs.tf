output "url" {
  description = "The run.app address (also the audience for identity tokens)"
  value       = google_cloudfunctions2_function.this.service_config[0].uri
}

output "service_name" {
  description = "The Cloud Run service behind the function"
  value       = google_cloudfunctions2_function.this.name
}
