"""Unit tests for multi-agent orchestration topology, Pydantic schemas, and AuditGateAgent."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from google.adk.agents import LoopAgent, ParallelAgent, SequentialAgent

from app.agent import create_app
from app.agents.planner_loop import AuditGateAgent, parse_audit_state
from app.config import Settings
from app.schemas import SustainabilityAudit, TripBrief


def _fake_invocation_ctx(state: dict[str, object]) -> SimpleNamespace:
    return SimpleNamespace(session=SimpleNamespace(state=state))


@pytest.mark.asyncio
async def test_audit_gate_escalates_only_on_clean_pass() -> None:
    gate = AuditGateAgent(name="audit_gate", min_passing_score=80)

    passing_state: dict[str, object] = {
        "audit_iterations": 0,
        "audit_result": SustainabilityAudit(
            grade="pass",
            score=94,
            estimated_cost_usd=680.0,
            estimated_co2_kg=26.0,
            violations=[],
            revision_instructions="",
        ).model_dump(),
    }
    events = [e async for e in gate._run_async_impl(_fake_invocation_ctx(passing_state))]  # type: ignore[arg-type]
    assert len(events) == 1
    assert events[0].actions.escalate is True
    assert events[0].actions.state_delta["audit_iterations"] == 1
    assert passing_state["audit_iterations"] == 1

    failing_state: dict[str, object] = {
        "audit_iterations": 0,
        "audit_result": json.dumps(
            {
                "grade": "fail",
                "score": 55,
                "estimated_cost_usd": 1200.0,
                "estimated_co2_kg": 160.0,
                "violations": ["Exceeded budget", "Selected flight over CO2 ceiling"],
                "revision_instructions": "Switch to EuroGreen Rail.",
            }
        ),
    }
    fail_events = [e async for e in gate._run_async_impl(_fake_invocation_ctx(failing_state))]  # type: ignore[arg-type]
    assert len(fail_events) == 1
    assert not fail_events[0].actions.escalate


def test_parse_audit_state_variants() -> None:
    model = SustainabilityAudit(
        grade="pass",
        score=90,
        estimated_cost_usd=400.0,
        estimated_co2_kg=20.0,
    )
    assert parse_audit_state(model)["score"] == 90  # type: ignore[index]
    assert parse_audit_state('{"grade": "pass", "score": 88}')["score"] == 88  # type: ignore[index]
    assert parse_audit_state("not json") is None


def test_agent_hierarchy_and_app_configuration() -> None:
    adk_app, coordinator, safety, obs = create_app(Settings(GREENROUTE_ENABLE_MCP_TOOLSET=False))
    assert adk_app.name == "app"
    assert adk_app.resumability_config is not None
    assert adk_app.resumability_config.is_resumable is True
    assert adk_app.events_compaction_config is not None
    assert adk_app.context_cache_config is not None
    assert safety in adk_app.plugins
    assert obs in adk_app.plugins

    assert coordinator.name == "greenroute_coordinator"
    sub_names = [a.name for a in coordinator.sub_agents]
    assert sub_names == ["trip_planning_pipeline", "booking_specialist"]

    pipeline = coordinator.sub_agents[0]
    assert isinstance(pipeline, SequentialAgent)
    assert [a.name for a in pipeline.sub_agents] == [
        "intake_agent",
        "parallel_research_team",
        "plan_and_audit_loop",
        "report_publisher",
    ]

    parallel = pipeline.sub_agents[1]
    assert isinstance(parallel, ParallelAgent)
    output_keys = [getattr(a, "output_key", None) for a in parallel.sub_agents]
    assert len(output_keys) == len(set(output_keys)) == 3  # zero parallel state key collisions

    loop = pipeline.sub_agents[2]
    assert isinstance(loop, LoopAgent)
    assert [a.name for a in loop.sub_agents] == [
        "itinerary_architect",
        "sustainability_auditor",
        "audit_gate",
    ]


def test_trip_brief_validation() -> None:
    brief = TripBrief(
        origin="London",
        destination="Amsterdam",
        nights=3,
        budget_usd=900.0,
        max_co2_kg=60.0,
        interests=["cycling", "food"],
    )
    assert brief.nights == 3

    # Verify both structured output schemas avoid JSON Schema keywords rejected by Gemini `types.Schema`
    for schema_cls in (TripBrief, SustainabilityAudit):
        raw_schema = json.dumps(schema_cls.model_json_schema())
        assert "exclusiveMinimum" not in raw_schema
        assert "exclusiveMaximum" not in raw_schema
