"""Top-level ADK App assembly for GreenRoute.

Exposes `root_agent` and `app` (`App(name="app", ...)`) matching ADK CLI, `adk web`,
`adk eval`, FastAPI, and Vertex AI Agent Runtime discovery conventions.
"""

from __future__ import annotations

import logging
from typing import Any

from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps import App, ResumabilityConfig
from google.adk.apps.app import EventsCompactionConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.models import Gemini
from google.adk.plugins import ReflectAndRetryToolPlugin
from google.genai import types

from app.agents.coordinator import build_root_agent
from app.config import Settings, get_settings
from app.observability.logging_config import configure_logging
from app.observability.telemetry import setup_telemetry
from app.plugins.observability import ObservabilityPlugin
from app.plugins.safety_guardrail import SafetyGuardrailPlugin

load_dotenv()
logger = logging.getLogger(__name__)


def _build_optional_bq_analytics_plugin(settings: Settings) -> list[Any]:
    """Attach ADK BigQueryAgentAnalyticsPlugin when configured via environment variables."""
    if not (settings.bq_analytics_dataset_id and settings.google_cloud_project):
        return []
    try:
        from google.adk.plugins.bigquery_agent_analytics_plugin import (
            BigQueryAgentAnalyticsPlugin,
            BigQueryLoggerConfig,
        )

        return [
            BigQueryAgentAnalyticsPlugin(
                project_id=settings.google_cloud_project,
                dataset_id=settings.bq_analytics_dataset_id,
                location=settings.google_cloud_location,
                config=BigQueryLoggerConfig(
                    gcs_bucket_name=settings.bq_analytics_gcs_bucket,
                    connection_id=settings.bq_analytics_connection_id,
                ),
            )
        ]
    except Exception as exc:  # pragma: no cover - optional gcp dependency
        logger.warning(
            "BigQueryAgentAnalyticsPlugin unavailable; continuing without BQ analytics: %s", exc
        )
        return []


def create_app(
    settings: Settings | None = None,
) -> tuple[App, LlmAgent, SafetyGuardrailPlugin, ObservabilityPlugin]:
    """Construct the configured ADK `App` with runner-wide plugins, caching, and compaction."""
    cfg = settings or get_settings()
    configure_logging(
        level=cfg.log_level,
        log_format=cfg.log_format,
        service_name=cfg.otel_service_name,
        project_id=cfg.google_cloud_project,
    )
    setup_telemetry(cfg)

    safety_plugin = SafetyGuardrailPlugin()
    observability_plugin = ObservabilityPlugin()
    retry_plugin = ReflectAndRetryToolPlugin(max_retries=2)

    plugins: list[Any] = [
        safety_plugin,
        observability_plugin,
        retry_plugin,
        *_build_optional_bq_analytics_plugin(cfg),
    ]

    built_root_agent = build_root_agent(cfg)
    summarizer_llm = Gemini(
        model=cfg.gemini_model,
        retry_options=types.HttpRetryOptions(attempts=2),
    )

    adk_app = App(
        name="app",
        root_agent=built_root_agent,
        plugins=plugins,
        resumability_config=ResumabilityConfig(is_resumable=True),
        events_compaction_config=EventsCompactionConfig(
            compaction_interval=cfg.compaction_interval,
            overlap_size=cfg.compaction_overlap,
            summarizer=LlmEventSummarizer(llm=summarizer_llm),
        ),
        context_cache_config=ContextCacheConfig(
            min_tokens=2048,
            ttl_seconds=1800,
            cache_intervals=10,
        ),
    )
    return adk_app, built_root_agent, safety_plugin, observability_plugin


app, root_agent, safety_guardrail_plugin, observability_plugin = create_app()
