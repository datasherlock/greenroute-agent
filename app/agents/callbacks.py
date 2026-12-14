"""ADK lifecycle callbacks for 4-scope state initialization and cross-session memory persistence."""

from __future__ import annotations

import logging
import time

from google.adk.agents.callback_context import CallbackContext

from app.config import get_settings
from app.schemas import TravelerProfile

logger = logging.getLogger(__name__)


async def initialize_session_state(callback_context: CallbackContext) -> None:
    """Populate default values across all 4 ADK state scopes before agent execution.

    Prevents `KeyError` crashes when agent instructions reference `{state_key}` placeholders
    on turn 1 and ensures policy invariants exist under `app:` scope.
    """
    settings = get_settings()
    state = callback_context.state

    # App-wide policy constants (`app:` scope)
    if "app:max_daily_co2_kg" not in state:
        state["app:max_daily_co2_kg"] = settings.max_daily_co2_kg
    if "app:booking_approval_threshold_usd" not in state:
        state["app:booking_approval_threshold_usd"] = settings.booking_approval_threshold_usd
    if "app:catalog_version" not in state:
        state["app:catalog_version"] = "2026.1-synthetic"

    # Cross-session user profile (`user:` scope)
    if "user:traveler_profile" not in state:
        state["user:traveler_profile"] = TravelerProfile().model_dump()

    # Session-scoped workflow slots (default scope)
    session_defaults: dict[str, object] = {
        "trip_brief": "Not yet captured.",
        "transit_research": "No transit research yet.",
        "stay_research": "No eco-stay research yet.",
        "activity_research": "No local activity research yet.",
        "draft_itinerary": "No draft itinerary yet.",
        "audit_result": "No sustainability audit yet.",
        "audit_iterations": 0,
        "final_artifact_name": "",
    }
    for key, default_val in session_defaults.items():
        if key not in state:
            state[key] = default_val

    # Invocation-only scratchpad (`temp:` scope)
    state["temp:invocation_started_epoch"] = time.time()
    state["temp:guardrail_blocked"] = False


async def persist_session_to_memory(callback_context: CallbackContext) -> None:
    """Write completed session interactions into the configured ADK MemoryService.

    Gracefully skips persistence if the active runner has no MemoryService attached
    or if the turn was blocked by a safety guardrail (preventing memory poisoning).
    """
    if callback_context.state.get("temp:guardrail_blocked"):
        logger.info("Skipping memory persistence for guardrail-blocked turn")
        return None

    try:
        await callback_context.add_session_to_memory()
    except ValueError:
        # ADK raises ValueError when no MemoryService is attached to the Runner.
        logger.debug("MemoryService not configured on runner; skipping add_session_to_memory")
    except Exception as exc:
        logger.warning("Unable to persist session to memory service: %s", exc)
    return None
