"""Root coordinator, deterministic SequentialAgent trip pipeline, and HITL booking specialist."""

from __future__ import annotations

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.models import Gemini
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from google.genai import types

from app.agents.callbacks import initialize_session_state, persist_session_to_memory
from app.agents.planner_loop import build_plan_and_audit_loop
from app.agents.researchers import build_parallel_research_team
from app.config import Settings, get_settings
from app.schemas import TripBrief
from app.tools.travel_tools import (
    book_itinerary_tool,
    save_itinerary_artifact,
    search_eco_stays,
    search_transit_routes,
    update_traveler_preferences,
)


def build_root_agent(settings: Settings | None = None) -> LlmAgent:
    """Assemble the complete GreenRoute multi-agent hierarchy."""
    cfg = settings or get_settings()
    model = Gemini(
        model=cfg.gemini_model,
        retry_options=types.HttpRetryOptions(attempts=3),
    )

    intake_agent = LlmAgent(
        name="intake_agent",
        model=model,
        description="Extracts structured trip parameters into a strict TripBrief schema.",
        generate_content_config=types.GenerateContentConfig(temperature=0.0),
        instruction="""
Extract the traveler's trip requirements into the TripBrief JSON schema.
Traveler profile defaults (use when user omits a detail): {user:traveler_profile}
Policy max daily CO2e (kg/day): {app:max_daily_co2_kg}

Defaults if unspecified:
- nights: 3
- budget_usd: 900.0 (budget tier: 600.0, balanced: 950.0, comfort: 1600.0)
- max_co2_kg: nights * 25.0
- preferred_transit_modes: ["rail", "ev_coach"]
""",
        output_schema=TripBrief,
        output_key="trip_brief",
    )

    parallel_research = build_parallel_research_team(cfg)
    plan_and_audit_loop = build_plan_and_audit_loop(cfg)

    report_publisher = LlmAgent(
        name="report_publisher",
        model=model,
        description="Persists the audited itinerary as a versioned ADK Artifact and presents the final summary.",
        include_contents="none",
        generate_content_config=types.GenerateContentConfig(temperature=0.2),
        instruction="""
You are the GreenRoute Report Publisher.
Inputs:
- Trip brief: {trip_brief}
- Final draft itinerary: {draft_itinerary}
- Sustainability audit result: {audit_result}

Task:
1. Call `save_itinerary_artifact` with a concise descriptive title and the clean Markdown itinerary report.
2. Present a crisp, structured response to the traveler containing:
   - Itinerary overview (transit, certified eco-stay, daily activities)
   - Verified cost total (USD), total CO2e (kg), carbon grade, and CO2 saved vs. flying
   - Sustainability audit score & pass/fail status
   - Saved artifact filename & version
   - An invitation to ask for adjustments or confirm if they want to book the itinerary.
""",
        tools=[save_itinerary_artifact],
        output_key="published_summary",
    )

    trip_planning_pipeline = SequentialAgent(
        name="trip_planning_pipeline",
        description=(
            "Full end-to-end sustainable trip planning workflow: structured intake -> "
            "parallel transit/stay/activity research -> iterative plan-and-carbon-audit loop -> "
            "versioned Markdown artifact publishing."
        ),
        sub_agents=[
            intake_agent,
            parallel_research,
            plan_and_audit_loop,
            report_publisher,
        ],
    )

    booking_specialist = LlmAgent(
        name="booking_specialist",
        model=model,
        description="Handles synthetic itinerary booking with human-in-the-loop approval for high-cost or high-CO2 trips.",
        generate_content_config=types.GenerateContentConfig(temperature=0.0),
        instruction="""
You are the GreenRoute Booking Specialist.
Current audited itinerary: {draft_itinerary}
Latest carbon report: {latest_carbon_report?}
Approval policy threshold (USD): {app:booking_approval_threshold_usd}

Task:
1. Confirm the traveler explicitly asked to book an itinerary and provided a traveler name (use a synthetic placeholder only if they ask you to proceed with a demo name).
2. Call `book_itinerary` using exact verified `total_cost_usd` and `carbon_kg` from the carbon report.
3. Report the resulting `booking_ref` clearly. Never fabricate a confirmation number without a tool response.
""",
        tools=[book_itinerary_tool],
    )

    coordinator = LlmAgent(
        name="greenroute_coordinator",
        model=model,
        description="Sustainable urban trip & carbon-aware concierge coordinator.",
        generate_content_config=types.GenerateContentConfig(temperature=0.2),
        instruction="""
You are GreenRoute, a carbon-aware sustainable travel concierge powered by Google ADK.

Current traveler profile (`user:` state): {user:traveler_profile}
Policy max daily CO2e: {app:max_daily_co2_kg} kg/day
Booking HITL approval threshold: ${app:booking_approval_threshold_usd} USD

How to handle user requests:
1. **Preference updates**: When the user shares home city, budget tier, transit preferences, dietary needs, accessibility needs, or carbon targets, call `update_traveler_preferences` immediately and confirm what was saved.
2. **Quick lookups**: For simple single-question lookups (e.g., "what trains go from London to Amsterdam?" or "eco hotels in Portland?"), call `search_transit_routes` or `search_eco_stays` directly and answer concisely using exact tool figures.
3. **Full trip planning**: When the user asks to plan a trip/itinerary (multi-day or end-to-end), delegate to `trip_planning_pipeline`.
4. **Booking requests**: When the user explicitly asks to book a finalized itinerary, delegate to `booking_specialist`.
5. **Strict grounding**: Never invent routes, hotels, prices, eco-certifications, or CO2 numbers. If a city is unsupported, list the supported synthetic demo cities returned by the tools.
""",
        tools=[
            PreloadMemoryTool(),
            update_traveler_preferences,
            search_transit_routes,
            search_eco_stays,
        ],
        sub_agents=[trip_planning_pipeline, booking_specialist],
        before_agent_callback=initialize_session_state,
        after_agent_callback=persist_session_to_memory,
    )
    return coordinator
