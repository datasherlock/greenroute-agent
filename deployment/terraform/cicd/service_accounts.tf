resource "google_service_account" "cicd_runner_sa" {
  account_id   = "${var.project_name}-cicd"
  display_name = "${var.project_name} GitHub Actions OIDC Deployer"
  project      = var.cicd_runner_project_id
  depends_on   = [google_project_service.cicd_services]
}

resource "google_service_account" "app_sa" {
  for_each     = local.deploy_project_ids
  account_id   = "${var.project_name}-app"
  display_name = "${var.project_name} (${each.key}) Runtime Service Account"
  project      = each.value
  depends_on   = [google_project_service.deploy_services]
}
