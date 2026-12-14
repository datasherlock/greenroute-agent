output "cloud_run_service_url" {
  description = "HTTPS endpoint of the deployed GreenRoute Cloud Run service."
  value       = google_cloud_run_v2_service.app.uri
}

output "runtime_service_account" {
  description = "Least-privilege service account email attached to Cloud Run."
  value       = google_service_account.app_sa.email
}

output "logs_bucket_name" {
  description = "GCS bucket used for ADK artifacts and GenAI completions."
  value       = google_storage_bucket.logs_data_bucket.name
}

output "telemetry_dataset_id" {
  description = "BigQuery dataset collecting GenAI logs and user feedback."
  value       = google_bigquery_dataset.telemetry_dataset.dataset_id
}

output "artifact_registry_repository" {
  description = "Artifact Registry repository path for Docker images."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.containers.repository_id}"
}
