variable "project_name" {
  type        = string
  description = "Base name for CI/CD, WIF, and Cloud Run resources."
  default     = "greenroute-agent"
}

variable "region" {
  type        = string
  description = "Primary Google Cloud region."
  default     = "us-central1"
}

variable "cicd_runner_project_id" {
  type        = string
  description = "GCP project hosting Artifact Registry and GitHub Actions Workload Identity Federation."
}

variable "staging_project_id" {
  type        = string
  description = "GCP project for the Staging environment."
}

variable "prod_project_id" {
  type        = string
  description = "GCP project for the Production environment."
}

variable "repository_owner" {
  type        = string
  description = "GitHub owner/organization allowed to authenticate via OIDC WIF."
}

variable "repository_name" {
  type        = string
  description = "GitHub repository name allowed to authenticate via OIDC WIF."
  default     = "greenroute-agent"
}

variable "app_sa_roles" {
  type        = list(string)
  description = "Runtime IAM roles granted to per-environment Cloud Run service accounts."
  default = [
    "roles/aiplatform.user",
    "roles/logging.logWriter",
    "roles/cloudtrace.agent",
    "roles/monitoring.metricWriter",
    "roles/bigquery.dataEditor",
    "roles/bigquery.jobUser",
  ]
}

variable "cicd_deploy_roles" {
  type        = list(string)
  description = "Least-privilege deployment roles granted to the GitHub Actions OIDC runner SA."
  default = [
    "roles/run.developer",
    "roles/iam.serviceAccountUser",
    "roles/storage.objectAdmin",
  ]
}
