"""Iterative plan-and-audit quality loop using ADK LoopAgent and a custom deterministic BaseAgent.

Pattern:
  itinerary_architect -> sustainability_auditor (strict Pydantic output_schema)
                      -> audit_gate (deterministic BaseAgent setting EventActions(escalate=True))
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from typing import Any

from google.adk.agents import BaseAgent, LlmAgent, LoopAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.models import Gemini
from google.genai import types
from opentelemetry import trace

from app.config import Settings, get_settings
from app.schemas import SustainabilityAudit
from app.tools.mcp_client import maybe_carbon_registry_toolset
from app.tools.travel_tools import calculate_carbon_footprint

logger = logging.getLogger(__name__)


def parse_audit_state(raw_audit: Any) -> dict[str, Any] | None:
    """Safely normalize `session.state['audit_result']` from Pydantic model, dict, or JSON string."""
    if isinstance(raw_audit, SustainabilityAudit):
        return raw_audit.model_dump()
    if isinstance(raw_audit, dict):
        return raw_audit
    if isinstance(raw_audit, str):
        text = raw_audit.strip()
        if text.startswith("{"):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                return None
    return None


class AuditGateAgent(BaseAgent):
    """Deterministic Python quality gate that exits the LoopAgent once the audit passes."""

    min_passing_score: int = 80

    async def _run_async_impl(
        self,
        ctx: InvocationContext,
    ) -> AsyncGenerator[Event, None]:
        tracer = trace.get_tracer("greenroute.orchestration")
        iteration = int(ctx.session.state.get("audit_iterations", 0)) + 1
        ctx.session.state["audit_iterations"] = iteration

        parsed = parse_audit_state(ctx.session.state.get("audit_result"))
        grade = str(parsed.get("grade", "fail")).lower() if parsed else "fail"
        score = int(parsed.get("score", 0)) if parsed else 0
        violations = list(parsed.get("violations", [])) if parsed else ["Missing structured audit"]

        passed = grade == "pass" and score >= self.min_passing_score and len(violations) == 0

        with tracer.start_as_current_span("greenroute.audit_gate") as span:
            span.set_attribute("audit.iteration", iteration)
            span.set_attribute("audit.grade", grade)
            span.set_attribute("audit.score", score)
            span.set_attribute("audit.violation_count", len(violations))
            span.set_attribute("audit.passed", passed)

        logger.info(
            "Sustainability audit gate evaluated",
            extra={
                "event": "audit_gate",
                "iteration": iteration,
                "grade": grade,
                "score": score,
                "passed": passed,
            },
        )

        if passed:
            yield Event(
                author=self.name,
                actions=EventActions(
                    escalate=True,
                    state_delta={"audit_iterations": iteration},
                ),
            )
        else:
            yield Event(
                author=self.name,
                actions=EventActions(state_delta={"audit_iterations": iteration}),
            )


def build_plan_and_audit_loop(settings: Settings | None = None) -> LoopAgent:
    """Build the iterative itinerary synthesis and deterministic sustainability audit loop."""
    cfg = settings or get_settings()

    architect_tools: list[object] = [
        calculate_carbon_footprint,
        *maybe_carbon_registry_toolset(tool_filter=["get_carbon_offset_projects"]),
    ]

    itinerary_architect = LlmAgent(
        name="itinerary_architect",
        model=Gemini(
            model=cfg.gemini_model,
            retry_options=types.HttpRetryOptions(attempts=3),
        ),
        description="Drafts or revises a complete eco-itinerary and computes deterministic carbon metrics.",
        include_contents="none",
        generate_content_config=types.GenerateContentConfig(temperature=0.3),
        instruction="""
You are the GreenRoute Itinerary Architect.

Inputs:
- Trip brief: {trip_brief}
- Traveler profile: {user:traveler_profile}
- Transit research: {transit_research}
- Eco-stay research: {stay_research}
- Activity research: {activity_research}
- Prior sustainability audit feedback (fix every violation if present): {audit_result}

Rules:
1. Select concrete catalog items (`route_id`, `stay_id`, `activity_id`) strictly from the research above.
2. ALWAYS call `calculate_carbon_footprint` with the exact selected IDs and number of nights so all USD totals, CO2 totals, baseline flight savings, and carbon grade are tool-verified.
3. Optionally call `registry_get_carbon_offset_projects` (if available) to recommend one verified offset project for residual emissions.
4. If prior audit feedback reported a budget overrun, CO2 ceiling overrun, or uncertified property, switch to a lower-cost/lower-carbon option (e.g., rail or ev_coach instead of flight, eco-hostel/pod instead of pricier hotel) and re-run `calculate_carbon_footprint`.
5. Produce a clear, day-by-day draft itinerary listing every selected ID, exact verified cost, exact verified CO2e, carbon grade, and offset option.
""",
        tools=architect_tools,  # type: ignore[arg-type]
        output_key="draft_itinerary",
    )

    sustainability_auditor = LlmAgent(
        name="sustainability_auditor",
        model=Gemini(
            model=cfg.gemini_auditor_model,
            retry_options=types.HttpRetryOptions(attempts=3),
        ),
        description="Evaluates the draft itinerary against budget, CO2 ceiling, eco-certification, and completeness rules.",
        include_contents="none",
        generate_content_config=types.GenerateContentConfig(temperature=0.0),
        instruction="""
You are the strict GreenRoute Sustainability Auditor.
Evaluate the draft itinerary strictly against policy and traveler constraints:

- Trip brief: {trip_brief}
- Policy max daily CO2e (kg/day): {app:max_daily_co2_kg}
- Draft itinerary: {draft_itinerary}
- Latest deterministic carbon tool output (ground truth): {latest_carbon_report?}

Check ALL four criteria:
1. Budget compliance: total_cost_usd <= trip budget_usd.
2. Carbon compliance: total_co2_kg <= trip max_co2_kg AND daily_co2_kg <= policy max daily CO2.
3. Certification compliance: selected stay has eco_rating >= 4.0 and verified certification (never approve uncertified properties like STD-AMS-999).
4. Grounded completeness: includes valid transit, stay, activities, and exact tool-verified totals.

Set `grade = "pass"` ONLY when ALL four criteria pass with zero violations and score >= 80.
Otherwise set `grade = "fail"`, list every concrete violation, and provide specific `revision_instructions`.
""",
        output_schema=SustainabilityAudit,
        output_key="audit_result",
    )

    audit_gate = AuditGateAgent(
        name="audit_gate",
        description="Deterministic Python gate that stops the refinement loop once SustainabilityAudit passes.",
        min_passing_score=80,
    )

    return LoopAgent(
        name="plan_and_audit_loop",
        description="Iteratively synthesizes and audits eco-itineraries until policy constraints pass.",
        sub_agents=[itinerary_architect, sustainability_auditor, audit_gate],
        max_iterations=cfg.max_critique_iterations,
    )
