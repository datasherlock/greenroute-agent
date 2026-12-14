"""Environment-driven factories for ADK Session, Memory, and Artifact services.

Supports clean switching between local development (`in_memory` / `sqlite`) and
managed Google Cloud services (`VertexAiSessionService`, `VertexAiMemoryBankService`,
and `GcsArtifactService`) without changing agent business logic.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from google.adk.artifacts import BaseArtifactService, InMemoryArtifactService
from google.adk.memory import BaseMemoryService, InMemoryMemoryService
from google.adk.sessions import BaseSessionService, InMemorySessionService

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RuntimeServices:
    """Bundle of ADK persistence services attached to a Runner or FastAPI app."""

    session_service: BaseSessionService
    memory_service: BaseMemoryService
    artifact_service: BaseArtifactService
    session_service_uri: str | None
    memory_service_uri: str | None
    artifact_service_uri: str | None


def build_session_service(
    settings: Settings | None = None,
) -> tuple[BaseSessionService, str | None]:
    """Instantiate the configured ADK SessionService and its URI representation."""
    cfg = settings or get_settings()

    if cfg.session_backend == "sqlite":
        from google.adk.sessions import DatabaseSessionService

        uri = cfg.sqlite_session_url
        logger.info("Using SQLite DatabaseSessionService", extra={"backend": "sqlite"})
        return DatabaseSessionService(db_url=uri), uri

    if cfg.session_backend == "vertex":
        if not cfg.google_cloud_project or not cfg.agent_engine_id:
            raise ValueError(
                "GREENROUTE_SESSION_BACKEND=vertex requires GOOGLE_CLOUD_PROJECT and AGENT_ENGINE_ID."
            )
        from google.adk.sessions import VertexAiSessionService

        service = VertexAiSessionService(
            project=cfg.google_cloud_project,
            location=cfg.google_cloud_location,
            agent_engine_id=cfg.agent_engine_id,
        )
        uri = f"agentengine://{cfg.agent_engine_id}"
        logger.info("Using VertexAiSessionService", extra={"backend": "vertex"})
        return service, uri

    return InMemorySessionService(), None


def build_memory_service(settings: Settings | None = None) -> tuple[BaseMemoryService, str | None]:
    """Instantiate the configured ADK MemoryService (InMemory or Vertex AI Memory Bank)."""
    cfg = settings or get_settings()

    if cfg.memory_backend == "vertex_memory_bank":
        if not cfg.google_cloud_project or not cfg.agent_engine_id:
            raise ValueError(
                "GREENROUTE_MEMORY_BACKEND=vertex_memory_bank requires "
                "GOOGLE_CLOUD_PROJECT and AGENT_ENGINE_ID."
            )
        from google.adk.memory import VertexAiMemoryBankService

        service = VertexAiMemoryBankService(
            project=cfg.google_cloud_project,
            location=cfg.google_cloud_location,
            agent_engine_id=cfg.agent_engine_id,
        )
        uri = f"agentengine://{cfg.agent_engine_id}"
        logger.info("Using VertexAiMemoryBankService", extra={"backend": "vertex_memory_bank"})
        return service, uri

    return InMemoryMemoryService(), None


def build_artifact_service(
    settings: Settings | None = None,
) -> tuple[BaseArtifactService, str | None]:
    """Instantiate the configured ADK ArtifactService (InMemory or GCS)."""
    cfg = settings or get_settings()

    if cfg.logs_bucket_name:
        try:
            from google.adk.artifacts import GcsArtifactService

            uri = f"gs://{cfg.logs_bucket_name}"
            logger.info("Using GcsArtifactService", extra={"bucket": cfg.logs_bucket_name})
            return GcsArtifactService(bucket_name=cfg.logs_bucket_name), uri
        except Exception as exc:  # pragma: no cover - fallback if GCP auth unavailable locally
            logger.warning(
                "Falling back to InMemoryArtifactService because GCS initialization failed: %s",
                exc,
            )

    return InMemoryArtifactService(), None


def build_runtime_services(settings: Settings | None = None) -> RuntimeServices:
    """Create the complete persistence triad (session, memory, artifact)."""
    cfg = settings or get_settings()
    session_svc, session_uri = build_session_service(cfg)
    memory_svc, memory_uri = build_memory_service(cfg)
    artifact_svc, artifact_uri = build_artifact_service(cfg)
    return RuntimeServices(
        session_service=session_svc,
        memory_service=memory_svc,
        artifact_service=artifact_svc,
        session_service_uri=session_uri,
        memory_service_uri=memory_uri,
        artifact_service_uri=artifact_uri,
    )


def summarize_memory_hits(response: Any) -> list[str]:
    """Extract concise text snippets from an ADK `SearchMemoryResponse`."""
    memories = getattr(response, "memories", None) or []
    snippets: list[str] = []
    for entry in memories:
        content = getattr(entry, "content", None)
        parts = getattr(content, "parts", None) or []
        text = " ".join(
            str(getattr(part, "text", "")).strip() for part in parts if getattr(part, "text", None)
        ).strip()
        if text:
            snippets.append(text)
    return snippets
