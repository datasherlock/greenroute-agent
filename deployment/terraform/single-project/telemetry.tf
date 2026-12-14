resource "google_bigquery_dataset" "telemetry_dataset" {
  project       = var.project_id
  dataset_id    = replace("${var.project_name}_telemetry", "-", "_")
  friendly_name = "${var.project_name} Telemetry"
  location      = var.region
  description   = "Telemetry dataset for ADK GenAI traces, prompt/response refs, and feedback logs."
  depends_on    = [google_project_service.services]
}

resource "google_bigquery_connection" "genai_telemetry_connection" {
  project       = var.project_id
  location      = var.region
  connection_id = "${var.project_name}-genai-telemetry"
  friendly_name = "${var.project_name} GenAI Telemetry Connection"
  cloud_resource {}
  depends_on = [google_project_service.services]
}

resource "time_sleep" "wait_for_bq_connection_sa" {
  create_duration = "10s"
  depends_on      = [google_bigquery_connection.genai_telemetry_connection]
}

resource "google_storage_bucket_iam_member" "telemetry_connection_access" {
  bucket     = google_storage_bucket.logs_data_bucket.name
  role       = "roles/storage.objectViewer"
  member     = "serviceAccount:${google_bigquery_connection.genai_telemetry_connection.cloud_resource[0].service_account_id}"
  depends_on = [time_sleep.wait_for_bq_connection_sa]
}

resource "google_logging_project_sink" "genai_logs_to_bq" {
  name                   = "${var.project_name}-genai-logs"
  project                = var.project_id
  destination            = "bigquery.googleapis.com/projects/${var.project_id}/datasets/${google_bigquery_dataset.telemetry_dataset.dataset_id}"
  filter                 = "log_name=\"projects/${var.project_id}/logs/gen_ai.client.inference.operation.details\""
  unique_writer_identity = true

  bigquery_options {
    use_partitioned_tables = true
  }

  depends_on = [google_bigquery_dataset.telemetry_dataset]
}

resource "google_logging_project_sink" "feedback_logs_to_bq" {
  name                   = "${var.project_name}-feedback"
  project                = var.project_id
  destination            = "bigquery.googleapis.com/projects/${var.project_id}/datasets/${google_bigquery_dataset.telemetry_dataset.dataset_id}"
  filter                 = var.feedback_logs_filter
  unique_writer_identity = true

  bigquery_options {
    use_partitioned_tables = true
  }

  depends_on = [google_bigquery_dataset.telemetry_dataset]
}

resource "google_bigquery_dataset_iam_member" "genai_logs_bq_writer" {
  project    = var.project_id
  dataset_id = google_bigquery_dataset.telemetry_dataset.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = google_logging_project_sink.genai_logs_to_bq.writer_identity
}

resource "google_bigquery_dataset_iam_member" "feedback_logs_bq_writer" {
  project    = var.project_id
  dataset_id = google_bigquery_dataset.telemetry_dataset.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = google_logging_project_sink.feedback_logs_to_bq.writer_identity
}

resource "google_bigquery_table" "completions_external_table" {
  project             = var.project_id
  dataset_id          = google_bigquery_dataset.telemetry_dataset.dataset_id
  table_id            = "completions"
  deletion_protection = false

  external_data_configuration {
    autodetect            = false
    source_format         = "NEWLINE_DELIMITED_JSON"
    source_uris           = ["gs://${google_storage_bucket.logs_data_bucket.name}/completions/*"]
    connection_id         = google_bigquery_connection.genai_telemetry_connection.name
    ignore_unknown_values = true
    max_bad_records       = 1000
  }

  schema = jsonencode([
    {
      name = "parts"
      type = "RECORD"
      mode = "REPEATED"
      fields = [
        { name = "type", type = "STRING", mode = "NULLABLE" },
        { name = "content", type = "STRING", mode = "NULLABLE" },
        { name = "mime_type", type = "STRING", mode = "NULLABLE" },
        { name = "uri", type = "STRING", mode = "NULLABLE" },
        { name = "id", type = "STRING", mode = "NULLABLE" },
        { name = "name", type = "STRING", mode = "NULLABLE" },
        { name = "arguments", type = "JSON", mode = "NULLABLE" },
        { name = "response", type = "JSON", mode = "NULLABLE" }
      ]
    },
    { name = "role", type = "STRING", mode = "NULLABLE" },
    { name = "index", type = "INTEGER", mode = "NULLABLE" }
  ])

  depends_on = [google_storage_bucket_iam_member.telemetry_connection_access]
}

resource "google_bigquery_table" "genai_logs_table" {
  project             = var.project_id
  dataset_id          = google_bigquery_dataset.telemetry_dataset.dataset_id
  table_id            = "gen_ai_client_inference_operation_details"
  deletion_protection = false
  description         = "Partitioned GenAI inference metadata exported from Cloud Logging."

  time_partitioning {
    type  = "DAY"
    field = "timestamp"
  }

  schema     = file("${path.module}/../shared/genai_logs_schema.json")
  depends_on = [google_bigquery_dataset.telemetry_dataset]
}

resource "google_bigquery_table" "completions_view" {
  project             = var.project_id
  dataset_id          = google_bigquery_dataset.telemetry_dataset.dataset_id
  table_id            = "completions_view"
  description         = "Unified view joining GenAI inference metadata with GCS completion payloads."
  deletion_protection = false

  view {
    query = templatefile("${path.module}/../shared/completions.sql", {
      project_id                 = var.project_id
      dataset_id                 = google_bigquery_dataset.telemetry_dataset.dataset_id
      completions_external_table = google_bigquery_table.completions_external_table.table_id
    })
    use_legacy_sql = false
  }

  depends_on = [
    google_bigquery_table.completions_external_table,
    google_bigquery_table.genai_logs_table,
  ]
}
