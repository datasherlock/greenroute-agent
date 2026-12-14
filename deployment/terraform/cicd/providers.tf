terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.12"
    }
  }
}

provider "google" {
  project               = var.cicd_runner_project_id
  region                = var.region
  user_project_override = true
}
