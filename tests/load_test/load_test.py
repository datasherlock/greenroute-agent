"""Locust SSE load test targeting GreenRoute's FastAPI /run_sse and /healthz endpoints."""

import json
import os
import time
import uuid

from locust import HttpUser, between, task


class GreenRouteUser(HttpUser):
    """Simulates concurrent travelers hitting /healthz and streaming ADK sessions."""

    wait_time = between(1, 3)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        token = os.environ.get("_ID_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    @task(1)
    def check_health(self) -> None:
        self.client.get("/healthz", headers=self._headers(), name="/healthz")

    @task(3)
    def query_low_carbon_transit(self) -> None:
        headers = self._headers()
        user_id = f"loadtest_{uuid.uuid4().hex[:8]}"
        session_resp = self.client.post(
            f"/apps/app/users/{user_id}/sessions",
            headers=headers,
            json={"state": {}},
            name="/apps/app/users/{user}/sessions",
        )
        if session_resp.status_code != 200:
            return
        session_id = session_resp.json()["id"]

        payload = {
            "app_name": "app",
            "user_id": user_id,
            "session_id": session_id,
            "new_message": {
                "role": "user",
                "parts": [{"text": "What is the lowest-carbon route from London to Amsterdam?"}],
            },
            "streaming": True,
        }
        start = time.perf_counter()
        with self.client.post(
            "/run_sse",
            headers=headers,
            json=payload,
            params={"alt": "sse"},
            stream=True,
            catch_response=True,
            name="/run_sse",
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}")
                return
            events = 0
            for raw_line in resp.iter_lines():
                if not raw_line:
                    continue
                line = raw_line.decode("utf-8")
                if line.startswith("data: "):
                    events += 1
                    try:
                        parsed = json.loads(line[6:])
                        if isinstance(parsed, dict) and parsed.get("code", 200) >= 400:
                            resp.failure(f"SSE error payload: {parsed}")
                            return
                    except json.JSONDecodeError:
                        pass
            if events == 0:
                resp.failure("Received empty SSE stream")
            else:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                self.environment.events.request.fire(
                    request_type="POST",
                    name="/run_sse_complete",
                    response_time=elapsed_ms,
                    response_length=events,
                    response=resp,
                    context={},
                )
