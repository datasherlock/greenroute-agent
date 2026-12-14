resource "google_project_service" "cicd_services" {
  for_each           = local.cicd_services
  project            = var.cicd_runner_project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "deploy_services" {
  for_each = {
    for pair in setproduct(keys(local.deploy_project_ids), tolist(local.env_services)) :
    "${pair[0]}-${pair[1]}" => {
      project = local.deploy_project_ids[pair[0]]
      service = pair[1]
    }
  }
  project            = each.value.project
  service            = each.value.service
  disable_on_destroy = false
}
