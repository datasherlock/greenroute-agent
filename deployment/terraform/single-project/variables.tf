variable "project_id" {
  type        = string
  description = "Google Cloud Project ID where GreenRoute resources will be deployed."
}

variable "project_name" {
  type        = string
  description = "Resource naming prefix."
  default     = "greenroute-agent"
}

variable "region" {
  type        = string
  description = "Primary Google Cloud region."
  default     = "us-central1"
}

variable "container_image" {
  type        = string
  description = "Initial container image URI (overridden by CI/CD deploys via lifecycle ignore_changes)."
  default     = "us-docker.pkg.dev/cloudrun/container/hello"
}

variable "min_instance_count" {
  type        = number
  description = "Minimum warm Cloud Run instances."
  default     = 0
}

variable "max_instance_count" {
  type        = number
  description = "Maximum Cloud Run instances."
  default     = 10
}

variable "feedback_logs_filter" {
  type        = string
  description = "Cloud Logging sink filter capturing structured /feedback records."
  default     = "jsonPayload.log_type=\"feedback\" jsonPayload.service_name=\"greenroute-agent\""
}

variable "app_sa_roles" {
  type        = list(string)
  description = "Least-privilege IAM roles assigned to the runtime Cloud Run service account."
  default = [
    "roles/aiplatform.user",
    "roles/logging.logWriter",
    "roles/cloudtrace.agent",
    "roles/monitoring.metricWriter",
    "roles/secretmanager.secretAccessor",
    "roles/bigquery.dataEditor",
    "roles/bigquery.jobUser",
    "roles/serviceusage.serviceUsageConsumer",
  ]
}
