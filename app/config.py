"""Typed runtime configuration for the GreenRoute ADK agent."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or a local `.env` file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Model configuration
    gemini_model: str = Field(default="gemini-3.8-flash", alias="GEMINI_MODEL")
    gemini_auditor_model: str = Field(
        default="gemini-3.8-flash",
        alias="GEMINI_AUDITOR_MODEL",
    )
    google_genai_use_vertexai: bool = Field(
        default=False,
        alias="GOOGLE_GENAI_USE_VERTEXAI",
    )
    google_cloud_project: str | None = Field(default=None, alias="GOOGLE_CLOUD_PROJECT")
    google_cloud_location: str = Field(default="global", alias="GOOGLE_CLOUD_LOCATION")

    # Persistence backends
    session_backend: Literal["in_memory", "sqlite", "vertex"] = Field(
        default="in_memory",
        alias="GREENROUTE_SESSION_BACKEND",
    )
    sqlite_session_url: str = Field(
        default="sqlite+aiosqlite:///./greenroute_sessions.db",
        alias="GREENROUTE_SQLITE_SESSION_URL",
    )
    memory_backend: Literal["in_memory", "vertex_memory_bank"] = Field(
        default="in_memory",
        alias="GREENROUTE_MEMORY_BACKEND",
    )
    agent_engine_id: str | None = Field(default=None, alias="AGENT_ENGINE_ID")
    logs_bucket_name: str | None = Field(default=None, alias="LOGS_BUCKET_NAME")

    # Synthetic catalog database path
    catalog_db_path: str = Field(
        default=":memory:",
        alias="GREENROUTE_CATALOG_DB_PATH",
    )

    # Domain policy & guardrails
    booking_approval_threshold_usd: float = Field(
        default=500.0,
        alias="GREENROUTE_BOOKING_APPROVAL_THRESHOLD_USD",
    )
    max_daily_co2_kg: float = Field(
        default=35.0,
        alias="GREENROUTE_MAX_DAILY_CO2_KG",
    )
    enable_mcp_toolset: bool = Field(
        default=True,
        alias="GREENROUTE_ENABLE_MCP_TOOLSET",
    )
    max_critique_iterations: int = Field(
        default=3,
        alias="GREENROUTE_MAX_CRITIQUE_ITERATIONS",
    )
    compaction_interval: int = Field(
        default=12,
        alias="GREENROUTE_COMPACTION_INTERVAL",
    )
    compaction_overlap: int = Field(
        default=2,
        alias="GREENROUTE_COMPACTION_OVERLAP",
    )

    # Observability & tracing
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_format: Literal["json", "text"] = Field(default="json", alias="LOG_FORMAT")
    otel_service_name: str = Field(default="greenroute-agent", alias="OTEL_SERVICE_NAME")
    otel_to_cloud: bool = Field(default=False, alias="OTEL_TO_CLOUD")
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None,
        alias="OTEL_EXPORTER_OTLP_ENDPOINT",
    )
    capture_message_content: str = Field(
        default="NO_CONTENT",
        alias="OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT",
    )
    bq_analytics_dataset_id: str | None = Field(
        default=None,
        alias="BQ_ANALYTICS_DATASET_ID",
    )
    bq_analytics_gcs_bucket: str | None = Field(
        default=None,
        alias="BQ_ANALYTICS_GCS_BUCKET",
    )
    bq_analytics_connection_id: str | None = Field(
        default=None,
        alias="BQ_ANALYTICS_CONNECTION_ID",
    )
    commit_sha: str = Field(default="dev", alias="COMMIT_SHA")
    agent_version: str = Field(default="1.0.0", alias="AGENT_VERSION")

    @property
    def project_root(self) -> Path:
        """Absolute path to the repository root directory."""
        return Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
