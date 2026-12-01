output "webapp_url" {
  description = "Open this in a browser"
  value       = module.webapp.url
}

output "analyser_url" {
  value = module.analyser.url
}

output "pipeline_url" {
  value = module.pipeline.url
}

output "run_pipeline_now" {
  description = "Manual pipeline run (PowerShell)"
  value       = "curl.exe -X POST -H \"Authorization: Bearer $(gcloud auth print-identity-token)\" -H \"Content-Type: application/json\" -d \"{}\" ${module.pipeline.url}"
}
