"""Unit tests for 4-scope session state, MemoryService persistence, and service factories."""

from __future__ import annotations

import pytest
from google.adk.events import Event
from google.adk.memory import InMemoryMemoryService
from google.adk.sessions import DatabaseSessionService, InMemorySessionService
from google.genai import types

from app.agents.callbacks import initialize_session_state, persist_session_to_memory
from app.config import Settings
from app.memory.services import build_runtime_services, summarize_memory_hits
from tests.conftest import FakeCallbackContext


@pytest.mark.asyncio
async def test_initialize_session_state_populates_all_four_scopes(
    fake_callback_context: FakeCallbackContext,
) -> None:
    await initialize_session_state(fake_callback_context)  # type: ignore[arg-type]
    state = fake_callback_context.state

    # App scope
    assert state["app:max_daily_co2_kg"] == 35.0
    assert state["app:booking_approval_threshold_usd"] == 500.0
    # User scope
    assert state["user:traveler_profile"]["budget_tier"] == "balanced"
    # Session scope
    assert "trip_brief" in state
    assert "audit_result" in state
    assert state["audit_iterations"] == 0
    # Temp scope
    assert state["temp:guardrail_blocked"] is False


@pytest.mark.asyncio
async def test_persist_session_to_memory_skips_blocked_turns(
    fake_callback_context: FakeCallbackContext,
) -> None:
    fake_callback_context.state["temp:guardrail_blocked"] = False
    await persist_session_to_memory(fake_callback_context)  # type: ignore[arg-type]
    assert fake_callback_context.memory_saves == 1

    # Blocked turns must never poison long-term memory
    fake_callback_context.state["temp:guardrail_blocked"] = True
    await persist_session_to_memory(fake_callback_context)  # type: ignore[arg-type]
    assert fake_callback_context.memory_saves == 1

    # Missing memory service degrades gracefully
    fake_callback_context.state["temp:guardrail_blocked"] = False
    fake_callback_context.raise_value_error_on_memory = True
    await persist_session_to_memory(fake_callback_context)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_cross_session_memory_recall_roundtrip() -> None:
    session_service = InMemorySessionService()
    memory_service = InMemoryMemoryService()

    session = await session_service.create_session(app_name="app", user_id="traveler-42")
    event = Event(
        author="user",
        content=types.Content(
            role="user",
            parts=[
                types.Part(text="I always prefer overnight electric trains and vegetarian dining.")
            ],
        ),
    )
    await session_service.append_event(session=session, event=event)
    refreshed = await session_service.get_session(
        app_name="app",
        user_id="traveler-42",
        session_id=session.id,
    )
    assert refreshed is not None
    await memory_service.add_session_to_memory(refreshed)

    response = await memory_service.search_memory(
        app_name="app",
        user_id="traveler-42",
        query="vegetarian trains",
    )
    snippets = summarize_memory_hits(response)
    assert any("vegetarian" in s.lower() for s in snippets)


def test_runtime_services_factory_backends(tmp_path: object) -> None:
    mem_services = build_runtime_services(Settings(GREENROUTE_SESSION_BACKEND="in_memory"))
    assert isinstance(mem_services.session_service, InMemorySessionService)
    assert mem_services.session_service_uri is None

    db_url = f"sqlite+aiosqlite:///{tmp_path}/sessions.db"
    sql_services = build_runtime_services(
        Settings(GREENROUTE_SESSION_BACKEND="sqlite", GREENROUTE_SQLITE_SESSION_URL=db_url)
    )
    assert isinstance(sql_services.session_service, DatabaseSessionService)
    assert sql_services.session_service_uri == db_url

    with pytest.raises(ValueError, match="AGENT_ENGINE_ID"):
        build_runtime_services(
            Settings(
                GREENROUTE_SESSION_BACKEND="vertex",
                GOOGLE_CLOUD_PROJECT=None,
                AGENT_ENGINE_ID=None,
            )
        )
