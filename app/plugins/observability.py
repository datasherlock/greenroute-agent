"""Runner-wide ADK OpenTelemetry & Structured Observability Plugin."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from google.adk.agents import BaseAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools import BaseTool, ToolContext
from opentelemetry import metrics, trace
from opentelemetry.trace import Status, StatusCode

logger = logging.getLogger(__name__)


@dataclass
class TelemetrySummary:
    """In-process snapshot of agent telemetry counters for diagnostics and unit tests."""

    agent_invocations: int = 0
    model_calls: int = 0
    tool_calls: int = 0
    tool_errors: int = 0
    prompt_tokens: int = 0
    candidates_tokens: int = 0
    total_tokens: int = 0
    tool_latencies_ms: dict[str, list[float]] = field(default_factory=dict)


class ObservabilityPlugin(BasePlugin):
    """Captures OpenTelemetry spans, metrics, token usage, and structured logs across all agents."""

    def __init__(self, name: str = "greenroute_observability") -> None:
        super().__init__(name=name)
        self._tracer = trace.get_tracer("greenroute.observability")
        meter = metrics.get_meter("greenroute.observability")
        self._llm_token_counter = meter.create_counter(
            name="greenroute.llm.tokens",
            unit="tokens",
            description="Cumulative LLM token usage by agent and token type.",
        )
        self._tool_latency_hist = meter.create_histogram(
            name="greenroute.tool.duration_ms",
            unit="ms",
            description="Latency distribution of tool calls in milliseconds.",
        )
        self._tool_error_counter = meter.create_counter(
            name="greenroute.tool.errors",
            unit="1",
            description="Count of tool errors by tool name.",
        )
        self.summary = TelemetrySummary()
        self._agent_starts: dict[str, float] = {}
        self._tool_starts: dict[str, float] = {}

    async def before_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> None:
        self.summary.agent_invocations += 1
        key = f"{callback_context.invocation_id}:{agent.name}"
        self._agent_starts[key] = time.perf_counter()
        logger.info(
            "Agent execution started",
            extra={
                "event": "agent_start",
                "agent_name": agent.name,
                "invocation_id": callback_context.invocation_id,
            },
        )
        return None

    async def after_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> None:
        key = f"{callback_context.invocation_id}:{agent.name}"
        started = self._agent_starts.pop(key, None)
        duration_ms = (
            round((time.perf_counter() - started) * 1000.0, 2) if started is not None else 0.0
        )
        with self._tracer.start_as_current_span(f"greenroute.agent.{agent.name}") as span:
            span.set_attribute("agent.name", agent.name)
            span.set_attribute("agent.invocation_id", str(callback_context.invocation_id))
            span.set_attribute("agent.duration_ms", duration_ms)
        logger.info(
            "Agent execution completed",
            extra={
                "event": "agent_end",
                "agent_name": agent.name,
                "invocation_id": callback_context.invocation_id,
                "duration_ms": duration_ms,
            },
        )
        return None

    async def before_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> LlmResponse | None:
        self.summary.model_calls += 1
        model_name = getattr(llm_request, "model", "unknown")
        logger.debug(
            "Model request dispatched",
            extra={
                "event": "llm_request",
                "agent_name": callback_context.agent_name,
                "model": str(model_name),
            },
        )
        return None

    async def after_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> LlmResponse | None:
        usage = getattr(llm_response, "usage_metadata", None)
        prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        cand_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        total_tokens = int(getattr(usage, "total_token_count", 0) or (prompt_tokens + cand_tokens))

        self.summary.prompt_tokens += prompt_tokens
        self.summary.candidates_tokens += cand_tokens
        self.summary.total_tokens += total_tokens

        attrs = {"agent.name": callback_context.agent_name}
        if prompt_tokens:
            self._llm_token_counter.add(prompt_tokens, {**attrs, "token_type": "input"})
        if cand_tokens:
            self._llm_token_counter.add(cand_tokens, {**attrs, "token_type": "output"})

        with self._tracer.start_as_current_span("greenroute.llm.usage") as span:
            span.set_attribute("agent.name", callback_context.agent_name)
            span.set_attribute("gen_ai.usage.input_tokens", prompt_tokens)
            span.set_attribute("gen_ai.usage.output_tokens", cand_tokens)
            span.set_attribute("gen_ai.usage.total_tokens", total_tokens)

        logger.info(
            "Model response received",
            extra={
                "event": "llm_response",
                "agent_name": callback_context.agent_name,
                "prompt_tokens": prompt_tokens,
                "candidates_tokens": cand_tokens,
                "total_tokens": total_tokens,
            },
        )
        return None

    async def before_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
    ) -> dict[str, Any] | None:
        self.summary.tool_calls += 1
        key = f"{tool_context.invocation_id}:{tool.name}"
        self._tool_starts[key] = time.perf_counter()
        logger.info(
            "Tool invocation started",
            extra={
                "event": "tool_start",
                "tool_name": tool.name,
                "arg_keys": sorted(tool_args.keys()),
            },
        )
        return None

    async def after_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        result: dict[str, Any],
    ) -> dict[str, Any] | None:
        _ = tool_args
        key = f"{tool_context.invocation_id}:{tool.name}"
        started = self._tool_starts.pop(key, None)
        duration_ms = (
            round((time.perf_counter() - started) * 1000.0, 2) if started is not None else 0.0
        )
        self.summary.tool_latencies_ms.setdefault(tool.name, []).append(duration_ms)

        status = str(result.get("status", "ok")) if isinstance(result, dict) else "ok"
        self._tool_latency_hist.record(duration_ms, {"tool.name": tool.name, "tool.status": status})

        with self._tracer.start_as_current_span(f"greenroute.tool.{tool.name}") as span:
            span.set_attribute("tool.name", tool.name)
            span.set_attribute("tool.status", status)
            span.set_attribute("tool.duration_ms", duration_ms)
            if status == "error":
                self.summary.tool_errors += 1
                self._tool_error_counter.add(1, {"tool.name": tool.name})
                span.set_status(Status(StatusCode.ERROR, str(result.get("error_code", "error"))))

        logger.info(
            "Tool invocation completed",
            extra={
                "event": "tool_end",
                "tool_name": tool.name,
                "status": status,
                "duration_ms": duration_ms,
            },
        )
        return None

    async def on_tool_error_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        error: Exception,
    ) -> dict[str, Any] | None:
        _ = (tool_args, tool_context)
        self.summary.tool_errors += 1
        self._tool_error_counter.add(1, {"tool.name": tool.name})
        with self._tracer.start_as_current_span(f"greenroute.tool_error.{tool.name}") as span:
            span.record_exception(error)
            span.set_status(Status(StatusCode.ERROR, str(error)))
        return None
