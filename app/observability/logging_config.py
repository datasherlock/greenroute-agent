"""Structured Cloud-Logging-compatible JSON logging with trace correlation and PII redaction."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}\b")
API_KEY_RE = re.compile(r"\b(?:AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9]{20,})\b")

_STANDARD_RECORD_FIELDS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
    }
)


def redact_sensitive_text(text: str) -> str:
    """Mask email addresses, phone numbers, and credential-like tokens in log text."""
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    redacted = API_KEY_RE.sub("[REDACTED_SECRET]", redacted)
    return redacted


class StructuredJsonFormatter(logging.Formatter):
    """Emit Google Cloud Logging compatible JSON lines enriched with active OTel trace context."""

    def __init__(
        self, service_name: str = "greenroute-agent", project_id: str | None = None
    ) -> None:
        super().__init__()
        self._service_name = service_name
        self._project_id = project_id

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "severity": record.levelname,
            "service": self._service_name,
            "logger": record.name,
            "message": redact_sensitive_text(record.getMessage()),
        }

        span = trace.get_current_span()
        span_ctx = span.get_span_context() if span is not None else None
        if span_ctx is not None and span_ctx.is_valid:
            trace_hex = f"{span_ctx.trace_id:032x}"
            span_hex = f"{span_ctx.span_id:016x}"
            payload["trace_id"] = trace_hex
            payload["span_id"] = span_hex
            if self._project_id:
                payload["logging.googleapis.com/trace"] = (
                    f"projects/{self._project_id}/traces/{trace_hex}"
                )
                payload["logging.googleapis.com/spanId"] = span_hex

        for key, value in record.__dict__.items():
            if key in _STANDARD_RECORD_FIELDS or key.startswith("_"):
                continue
            payload[key] = redact_sensitive_text(value) if isinstance(value, str) else value

        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))

        return json.dumps(payload, default=str)


def configure_logging(
    level: str = "INFO",
    log_format: str = "json",
    service_name: str = "greenroute-agent",
    project_id: str | None = None,
) -> None:
    """Configure root Python logging with either JSON or concise human-readable formatting."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler()
    if log_format == "json":
        handler.setFormatter(
            StructuredJsonFormatter(service_name=service_name, project_id=project_id)
        )
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))

    root.handlers = [handler]
