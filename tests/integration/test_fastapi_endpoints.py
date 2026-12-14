"""Integration tests for FastAPI health probes, A2A Agent Card, and feedback logging."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.fast_api_app import create_fastapi_app


def test_fastapi_health_ready_a2a_and_feedback() -> None:
    test_app = create_fastapi_app(
        Settings(GREENROUTE_ENABLE_MCP_TOOLSET=False, OTEL_TO_CLOUD=False)
    )
    client = TestClient(test_app)

    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert "session_backend" in ready.json()

    card = client.get("/.well-known/agent.json")
    assert card.status_code == 200
    card_data = card.json()
    assert card_data["name"] == "GreenRoute Sustainable Travel Concierge"
    assert card_data["capabilities"]["streaming"] is True
    assert len(card_data["skills"]) >= 2

    fb = client.post(
        "/feedback",
        json={
            "score": 5,
            "user_id": "synthetic-user-1",
            "session_id": "sess-123",
            "text": "Great rail recommendation and accurate CO2 savings.",
        },
    )
    assert fb.status_code == 200
    assert fb.json()["status"] == "recorded"

    bad_fb = client.post("/feedback", json={"score": 99})
    assert bad_fb.status_code == 422
