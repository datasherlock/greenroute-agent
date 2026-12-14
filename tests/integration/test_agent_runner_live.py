"""Optional live Gemini integration test (skipped by default unless RUN_LIVE_TESTS=1)."""

from __future__ import annotations

import os

import pytest
from google.adk.artifacts import InMemoryArtifactService
from google.adk.memory import InMemoryMemoryService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agent import create_app


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_end_to_end_trip_query() -> None:
    if os.getenv("RUN_LIVE_TESTS") != "1":
        pytest.skip("Set RUN_LIVE_TESTS=1 with Gemini/Vertex credentials to run live LLM tests.")

    adk_app, _, _, obs_plugin = create_app()
    session_service = InMemorySessionService()
    memory_service = InMemoryMemoryService()
    artifact_service = InMemoryArtifactService()

    runner = Runner(
        app=adk_app,
        session_service=session_service,
        memory_service=memory_service,
        artifact_service=artifact_service,
    )
    session = await session_service.create_session(app_name="app", user_id="live-smoke-user")

    events = []
    async for event in runner.run_async(
        user_id="live-smoke-user",
        session_id=session.id,
        new_message=types.Content(
            role="user",
            parts=[
                types.Part(
                    text="What are the lowest-carbon transit routes from London to Amsterdam?"
                )
            ],
        ),
    ):
        events.append(event)

    final_texts = [
        part.text
        for event in events
        if event.content and event.content.parts
        for part in event.content.parts
        if getattr(part, "text", None)
    ]
    joined = "\n".join(final_texts)
    assert "EuroGreen Rail" in joined or "TR-LON-AMS-01" in joined
    assert obs_plugin.summary.tool_calls >= 1
    assert obs_plugin.summary.total_tokens > 0
