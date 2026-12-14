resource "google_artifact_registry_repository" "containers" {
  project       = var.cicd_runner_project_id
  location      = var.region
  repository_id = "${var.project_name}-containers"
  description   = "Shared immutable container registry for Staging and Production promotions."
  format        = "DOCKER"
  depends_on    = [google_project_service.cicd_services]
}

resource "google_storage_bucket" "logs_data_bucket" {
  for_each                    = local.deploy_project_ids
  name                        = "${each.value}-${var.project_name}-logs"
  location                    = var.region
  project                     = each.value
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  depends_on                  = [google_project_service.deploy_services]
}
