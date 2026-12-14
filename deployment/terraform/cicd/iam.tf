data "google_project" "cicd_project" {
  project_id = var.cicd_runner_project_id
}

data "google_project" "deploy_projects" {
  for_each   = local.deploy_project_ids
  project_id = each.value
}

resource "google_project_iam_member" "cicd_artifact_writer" {
  project    = var.cicd_runner_project_id
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${google_service_account.cicd_runner_sa.email}"
  depends_on = [google_project_service.cicd_services]
}

resource "google_project_iam_member" "cicd_deploy_roles" {
  for_each = {
    for pair in setproduct(keys(local.deploy_project_ids), var.cicd_deploy_roles) :
    "${pair[0]}-${pair[1]}" => {
      project = local.deploy_project_ids[pair[0]]
      role    = pair[1]
    }
  }
  project    = each.value.project
  role       = each.value.role
  member     = "serviceAccount:${google_service_account.cicd_runner_sa.email}"
  depends_on = [google_project_service.deploy_services]
}

resource "google_project_iam_member" "app_sa_roles" {
  for_each = {
    for pair in setproduct(keys(local.deploy_project_ids), var.app_sa_roles) :
    "${pair[0]}-${pair[1]}" => {
      env     = pair[0]
      project = local.deploy_project_ids[pair[0]]
      role    = pair[1]
    }
  }
  project    = each.value.project
  role       = each.value.role
  member     = "serviceAccount:${google_service_account.app_sa[each.value.env].email}"
  depends_on = [google_project_service.deploy_services]
}

resource "google_project_iam_member" "cloud_run_ar_reader" {
  for_each   = local.deploy_project_ids
  project    = var.cicd_runner_project_id
  role       = "roles/artifactregistry.reader"
  member     = "serviceAccount:service-${data.google_project.deploy_projects[each.key].number}@serverless-robot-prod.iam.gserviceaccount.com"
  depends_on = [google_project_service.cicd_services]
}
