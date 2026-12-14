"""Production FastAPI server exposing ADK APIs, SSE streaming, A2A metadata, health probes, and feedback."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from google.adk.cli.fast_api import get_fast_api_app

from app.config import Settings, get_settings
from app.memory.services import build_runtime_services
from app.observability.logging_config import configure_logging
from app.observability.telemetry import setup_telemetry
from app.schemas import Feedback

logger = logging.getLogger(__name__)


def build_agent_card_document(
    settings: Settings, base_url: str = "http://localhost:8080"
) -> dict[str, Any]:
    """Build an A2A-compliant Agent Card payload describing GreenRoute's capabilities."""
    return {
        "name": "GreenRoute Sustainable Travel Concierge",
        "description": (
            "Multi-agent carbon-aware trip planner built on Google ADK with parallel research, "
            "deterministic carbon auditing, MCP eco-certification verification, cross-session memory, "
            "and HITL booking confirmation."
        ),
        "url": base_url,
        "version": settings.agent_version,
        "protocolVersion": "0.3.0",
        "capabilities": {
            "streaming": True,
            "pushNotifications": False,
            "stateTransitionHistory": True,
        },
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain", "text/markdown"],
        "skills": [
            {
                "id": "sustainable_trip_planning",
                "name": "Sustainable Trip Planning & Carbon Audit",
                "description": "Plans multi-day low-carbon itineraries with verified eco-stays and deterministic CO2e scoring.",
                "tags": ["sustainability", "travel", "carbon-audit", "adk"],
            },
            {
                "id": "eco_booking_with_hitl",
                "name": "Policy-Gated Eco Booking",
                "description": "Commits synthetic reservations with human-in-the-loop approval above cost/CO2 thresholds.",
                "tags": ["booking", "hitl", "guardrails"],
            },
        ],
    }


def create_fastapi_app(settings: Settings | None = None) -> FastAPI:
    """Create the configured FastAPI application wrapping ADK's runtime."""
    cfg = settings or get_settings()
    configure_logging(
        level=cfg.log_level,
        log_format=cfg.log_format,
        service_name=cfg.otel_service_name,
        project_id=cfg.google_cloud_project,
    )
    setup_telemetry(cfg)

    services = build_runtime_services(cfg)
    agents_dir = str(Path(__file__).resolve().parent.parent)
    allow_origins = [
        origin.strip() for origin in os.getenv("ALLOW_ORIGINS", "").split(",") if origin.strip()
    ] or None

    fastapi_app: FastAPI = get_fast_api_app(
        agents_dir=agents_dir,
        web=True,
        a2a=False,
        session_service_uri=services.session_service_uri,
        artifact_service_uri=services.artifact_service_uri,
        memory_service_uri=services.memory_service_uri,
        allow_origins=allow_origins,
        otel_to_cloud=cfg.otel_to_cloud,
    )
    fastapi_app.title = "GreenRoute Sustainable Travel Agent"
    fastapi_app.description = (
        "Production-ready Google ADK multi-agent API with SSE streaming, A2A discovery, "
        "OpenTelemetry tracing, and structured feedback capture."
    )
    fastapi_app.version = cfg.agent_version

    @fastapi_app.get("/healthz", tags=["ops"])
    def healthz() -> dict[str, str]:
        """Liveness probe for Cloud Run / Kubernetes."""
        return {
            "status": "ok",
            "service": cfg.otel_service_name,
            "version": cfg.agent_version,
        }

    @fastapi_app.get("/readyz", tags=["ops"])
    def readyz() -> dict[str, Any]:
        """Readiness probe reporting configured runtime backends without exposing secrets."""
        return {
            "status": "ready",
            "model": cfg.gemini_model,
            "session_backend": cfg.session_backend,
            "memory_backend": cfg.memory_backend,
            "mcp_enabled": cfg.enable_mcp_toolset,
            "otel_to_cloud": cfg.otel_to_cloud,
        }

    @fastapi_app.get("/.well-known/agent.json", tags=["a2a"])
    def agent_card() -> dict[str, Any]:
        """Expose the A2A Agent Card discovery document."""
        public_url = os.getenv("PUBLIC_BASE_URL", "http://localhost:8080")
        return build_agent_card_document(cfg, base_url=public_url)

    @fastapi_app.post("/feedback", tags=["observability"])
    def collect_feedback(feedback: Feedback) -> dict[str, str]:
        """Capture structured user feedback for Cloud Logging / BigQuery evaluation sinks."""
        logger.info(
            "User feedback recorded",
            extra={
                "log_type": feedback.log_type,
                "service_name": cfg.otel_service_name,
                "score": feedback.score,
                "user_id": feedback.user_id,
                "session_id": feedback.session_id,
                "invocation_id": feedback.invocation_id,
                "feedback_text": feedback.text or "",
            },
        )
        return {"status": "recorded"}

    return fastapi_app


app = create_fastapi_app()


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)  # nosec B104
