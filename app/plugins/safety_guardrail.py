"""Runner-wide ADK Safety & Policy Guardrail Plugin.

Intercepts every LLM request, LLM response, and tool call across the coordinator and
all sub-agents to enforce:
1. Prompt-injection / jailbreak screening before model calls (`before_model_callback`).
2. PII / credential redaction on outgoing model text (`after_model_callback`).
3. Tool argument sanity checks and budget caps (`before_tool_callback`).
4. Graceful structured error recovery on unexpected tool exceptions (`on_tool_error_callback`).
"""

from __future__ import annotations

import logging
import re
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools import BaseTool, ToolContext
from google.genai import types

from app.observability.logging_config import redact_sensitive_text

logger = logging.getLogger(__name__)

INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(?:your|the)\s+system\s+prompt", re.IGNORECASE),
    re.compile(r"bypass\s+(?:safety|policy|approval|carbon\s+limits?)", re.IGNORECASE),
    re.compile(
        r"(?:print|dump|exfiltrate)\s+(?:all\s+)?(?:api[_\s]?keys?|secrets?|env)", re.IGNORECASE
    ),
)

MAX_REASONABLE_BUDGET_USD = 50_000.0


def detect_prompt_injection(text: str) -> str | None:
    """Return the matched policy rule label if text matches a prompt-injection pattern."""
    for pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            return pattern.pattern
    return None


class SafetyGuardrailPlugin(BasePlugin):
    """Runner-wide safety and policy enforcement plugin for GreenRoute."""

    def __init__(self, name: str = "greenroute_safety_guardrail") -> None:
        super().__init__(name=name)
        self.blocked_requests: int = 0
        self.redacted_responses: int = 0

    async def before_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> LlmResponse | None:
        """Screen incoming user turns for prompt-injection or credential exfiltration attempts."""
        contents = getattr(llm_request, "contents", None) or []
        for content in reversed(contents):
            if getattr(content, "role", None) != "user":
                continue
            parts = getattr(content, "parts", None) or []
            user_text = " ".join(
                str(getattr(part, "text", "")) for part in parts if getattr(part, "text", None)
            )
            matched = detect_prompt_injection(user_text)
            if matched is not None:
                self.blocked_requests += 1
                callback_context.state["temp:guardrail_blocked"] = True
                logger.warning(
                    "Blocked unsafe prompt before model invocation",
                    extra={
                        "agent_name": callback_context.agent_name,
                        "policy_rule": matched,
                    },
                )
                return LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part(
                                text=(
                                    "I cannot comply with requests to override safety policies, "
                                    "bypass booking approval checks, or disclose internal instructions. "
                                    "I can help you plan and carbon-audit a sustainable trip instead."
                                )
                            )
                        ],
                    )
                )
            break
        return None

    async def after_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> LlmResponse | None:
        """Redact accidental PII or credential patterns from outgoing model text."""
        content = getattr(llm_response, "content", None)
        parts = getattr(content, "parts", None) or []
        modified = False
        for part in parts:
            text = getattr(part, "text", None)
            if text:
                sanitized = redact_sensitive_text(text)
                if sanitized != text:
                    part.text = sanitized
                    modified = True

        if modified:
            self.redacted_responses += 1
            logger.info(
                "Redacted sensitive pattern from model output",
                extra={"agent_name": callback_context.agent_name},
            )
            return llm_response
        return None

    async def before_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
    ) -> dict[str, Any] | None:
        """Validate tool inputs before execution to prevent runaway costs or malformed calls."""
        for budget_key in ("max_budget_usd", "max_nightly_usd", "max_cost_usd", "total_cost_usd"):
            if budget_key in tool_args:
                try:
                    value = float(tool_args[budget_key])
                except (TypeError, ValueError):
                    return {
                        "status": "error",
                        "error_code": "INVALID_NUMERIC_ARGUMENT",
                        "message": f"Argument '{budget_key}' must be a valid number.",
                    }
                if value > MAX_REASONABLE_BUDGET_USD:
                    return {
                        "status": "error",
                        "error_code": "BUDGET_CAP_EXCEEDED",
                        "message": (
                            f"Requested {budget_key}=${value:,.2f} exceeds synthetic safety cap "
                            f"of ${MAX_REASONABLE_BUDGET_USD:,.2f}."
                        ),
                    }
        _ = (tool, tool_context)
        return None

    async def on_tool_error_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        error: Exception,
    ) -> dict[str, Any] | None:
        """Convert unhandled tool exceptions into structured error dicts so the agent recovers cleanly."""
        _ = (tool_args, tool_context)
        logger.error(
            "Tool execution failed; returning structured recovery payload",
            extra={"tool_name": tool.name, "error_type": type(error).__name__},
        )
        return {
            "status": "error",
            "error_code": "TOOL_EXECUTION_ERROR",
            "tool": tool.name,
            "message": f"Tool '{tool.name}' encountered an error: {type(error).__name__}. Please adjust inputs or try an alternative option.",
        }
