"""OpenTelemetry distributed tracing, metrics, and GenAI telemetry setup."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from opentelemetry import metrics, trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

_TELEMETRY_CONFIGURED = False


@dataclass(frozen=True)
class TelemetryHandles:
    """Handles returned by `setup_telemetry` for runtime and test inspection."""

    tracer: trace.Tracer
    meter: metrics.Meter
    exporter_mode: str


def _configure_genai_upload_env(settings: Settings) -> None:
    """Apply OpenTelemetry GenAI semantic-convention env vars for GCS/BQ completion logging."""
    os.environ.setdefault("ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS", "false")
    os.environ.setdefault(
        "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT",
        settings.capture_message_content,
    )
    if settings.logs_bucket_name:
        os.environ.setdefault("OTEL_SEMCONV_STABILITY_OPT_IN", "gen_ai_latest_experimental")
        os.environ.setdefault("OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK", "upload")
        os.environ.setdefault("OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT", "jsonl")
        os.environ.setdefault(
            "OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH",
            f"gs://{settings.logs_bucket_name}/completions",
        )
        os.environ.setdefault(
            "OTEL_RESOURCE_ATTRIBUTES",
            f"service.namespace={settings.otel_service_name},service.version={settings.commit_sha}",
        )


def setup_telemetry(
    settings: Settings | None = None,
    custom_span_exporter: SpanExporter | None = None,
    force_reconfigure: bool = False,
) -> TelemetryHandles:
    """Initialize OpenTelemetry TracerProvider, MeterProvider, and GenAI telemetry env vars.

    Exporter precedence:
    1. `custom_span_exporter` (used by tests via `InMemorySpanExporter`)
    2. `OTEL_EXPORTER_OTLP_ENDPOINT` (local Jaeger / OTel Collector via OTLP HTTP)
    3. `OTEL_TO_CLOUD=true` (Google Cloud Trace via `CloudTraceSpanExporter`)
    4. No-op SDK provider (valid trace/span IDs emitted locally without external network calls)
    """
    global _TELEMETRY_CONFIGURED
    cfg = settings or get_settings()
    _configure_genai_upload_env(cfg)

    resource = Resource.create(
        {
            "service.name": cfg.otel_service_name,
            "service.version": cfg.agent_version,
            "deployment.commit_sha": cfg.commit_sha,
        }
    )

    exporter_mode = "noop"
    if not _TELEMETRY_CONFIGURED or force_reconfigure or custom_span_exporter is not None:
        provider = TracerProvider(resource=resource)

        if custom_span_exporter is not None:
            provider.add_span_processor(SimpleSpanProcessor(custom_span_exporter))
            exporter_mode = "custom"
        elif cfg.otel_exporter_otlp_endpoint:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            endpoint = cfg.otel_exporter_otlp_endpoint.rstrip("/")
            if not endpoint.endswith("/v1/traces"):
                endpoint = f"{endpoint}/v1/traces"
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
            exporter_mode = "otlp_http"
        elif cfg.otel_to_cloud:
            try:
                from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter

                provider.add_span_processor(
                    BatchSpanProcessor(CloudTraceSpanExporter(project_id=cfg.google_cloud_project))
                )
                exporter_mode = "cloud_trace"
            except Exception as exc:  # pragma: no cover - optional gcp dependency
                logger.warning(
                    "CloudTraceSpanExporter unavailable; continuing without cloud export: %s", exc
                )

        if force_reconfigure or not _TELEMETRY_CONFIGURED:
            trace.set_tracer_provider(provider)
            metrics.set_meter_provider(MeterProvider(resource=resource))
            _TELEMETRY_CONFIGURED = True
        elif custom_span_exporter is not None:
            # Attach custom exporter directly to existing provider when OTel disallows overriding global provider.
            current = trace.get_tracer_provider()
            if isinstance(current, TracerProvider):
                current.add_span_processor(SimpleSpanProcessor(custom_span_exporter))

    tracer = trace.get_tracer("greenroute.agent", cfg.agent_version)
    meter = metrics.get_meter("greenroute.agent", cfg.agent_version)
    return TelemetryHandles(tracer=tracer, meter=meter, exporter_mode=exporter_mode)
