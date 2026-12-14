"""Standalone Agent-to-Agent (A2A) protocol server exposing GreenRoute via `to_a2a()`."""

from __future__ import annotations

import os

from google.adk.a2a.utils.agent_to_a2a import to_a2a

from app.agent import root_agent

PORT = int(os.getenv("A2A_PORT", "8001"))
HOST = os.getenv("A2A_HOST", "localhost")

a2a_app = to_a2a(root_agent, host=HOST, port=PORT)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(a2a_app, host="0.0.0.0", port=PORT)  # nosec B104
