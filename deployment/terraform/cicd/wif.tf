# Keyless GitHub Actions authentication via Workload Identity Federation (OIDC).
# Scoped strictly to `repository_owner/repository_name` via attribute_condition.

resource "google_iam_workload_identity_pool" "github_pool" {
  project                   = var.cicd_runner_project_id
  workload_identity_pool_id = "${var.project_name}-github-pool"
  display_name              = "GitHub Actions Pool (${var.project_name})"
  depends_on                = [google_project_service.cicd_services]
}

resource "google_iam_workload_identity_pool_provider" "github_provider" {
  project                            = var.cicd_runner_project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.github_pool.workload_identity_pool_id
  workload_identity_pool_provider_id = "${var.project_name}-github-oidc"
  display_name                       = "GitHub Actions OIDC Provider"

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }

  attribute_mapping = {
    "google.subject"             = "assertion.sub"
    "attribute.repository"       = "assertion.repository"
    "attribute.repository_owner" = "assertion.repository_owner"
  }

  attribute_condition = "attribute.repository == '${var.repository_owner}/${var.repository_name}'"
  depends_on          = [google_project_service.cicd_services]
}

resource "google_service_account_iam_member" "github_wif_binding" {
  service_account_id = google_service_account.cicd_runner_sa.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/projects/${data.google_project.cicd_project.number}/locations/global/workloadIdentityPools/${google_iam_workload_identity_pool.github_pool.workload_identity_pool_id}/attribute.repository/${var.repository_owner}/${var.repository_name}"
}
