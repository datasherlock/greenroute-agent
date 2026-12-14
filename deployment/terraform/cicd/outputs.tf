output "wif_pool_id" {
  description = "Workload Identity Pool ID for GitHub Actions secrets."
  value       = google_iam_workload_identity_pool.github_pool.workload_identity_pool_id
}

output "wif_provider_id" {
  description = "Workload Identity Provider ID for GitHub Actions secrets."
  value       = google_iam_workload_identity_pool_provider.github_provider.workload_identity_pool_provider_id
}

output "cicd_runner_service_account" {
  description = "Service account email for GitHub Actions OIDC authentication."
  value       = google_service_account.cicd_runner_sa.email
}

output "app_service_accounts" {
  description = "Per-environment Cloud Run runtime service accounts."
  value       = { for env, sa in google_service_account.app_sa : env => sa.email }
}

output "artifact_registry_repo" {
  description = "Artifact Registry repository ID."
  value       = google_artifact_registry_repository.containers.repository_id
}
