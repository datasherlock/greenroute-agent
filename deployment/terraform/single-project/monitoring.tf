resource "google_monitoring_alert_policy" "cloud_run_5xx_errors" {
  project      = var.project_id
  display_name = "${var.project_name} - Cloud Run 5xx Error Rate Alert"
  combiner     = "OR"

  conditions {
    display_name = "5xx responses > 5 per minute"
    condition_threshold {
      filter          = "resource.type = \"cloud_run_revision\" AND resource.labels.service_name = \"${var.project_name}\" AND metric.type = \"run.googleapis.com/request_count\" AND metric.labels.response_code_class = \"5xx\""
      comparison      = "COMPARISON_GT"
      threshold_value = 5
      duration        = "60s"

      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_RATE"
      }
    }
  }

  documentation {
    content   = "GreenRoute Cloud Run revision emitted elevated 5xx errors. Inspect Cloud Trace and structured logs filtered by service=${var.project_name}."
    mime_type = "text/markdown"
  }

  depends_on = [google_project_service.services]
}

resource "google_monitoring_alert_policy" "cloud_run_p95_latency" {
  project      = var.project_id
  display_name = "${var.project_name} - High P95 Request Latency"
  combiner     = "OR"

  conditions {
    display_name = "P95 latency > 15s"
    condition_threshold {
      filter          = "resource.type = \"cloud_run_revision\" AND resource.labels.service_name = \"${var.project_name}\" AND metric.type = \"run.googleapis.com/request_latencies\""
      comparison      = "COMPARISON_GT"
      threshold_value = 15000
      duration        = "180s"

      aggregations {
        alignment_period     = "60s"
        per_series_aligner   = "ALIGN_PERCENTILE_95"
        cross_series_reducer = "REDUCE_MEAN"
      }
    }
  }

  documentation {
    content   = "GreenRoute P95 latency exceeded 15 seconds. Check Gemini model retry rates, parallel researcher timings, and audit loop iterations in Cloud Trace."
    mime_type = "text/markdown"
  }

  depends_on = [google_project_service.services]
}
