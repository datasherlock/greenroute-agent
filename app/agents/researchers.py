"""Concurrent fan-out specialist researchers using ADK ParallelAgent.

Each specialist operates with isolated context (`include_contents='none'`) and writes
to its own dedicated `output_key` to eliminate state race conditions.
"""

from __future__ import annotations

from google.adk.agents import LlmAgent, ParallelAgent
from google.adk.models import Gemini
from google.genai import types

from app.config import Settings, get_settings
from app.tools.mcp_client import maybe_carbon_registry_toolset
from app.tools.travel_tools import (
    search_eco_stays,
    search_local_activities,
    search_transit_routes,
)


def _make_model(model_name: str) -> Gemini:
    return Gemini(
        model=model_name,
        retry_options=types.HttpRetryOptions(attempts=3),
    )


def build_parallel_research_team(settings: Settings | None = None) -> ParallelAgent:
    """Construct the 3-way concurrent research ParallelAgent."""
    cfg = settings or get_settings()
    model = _make_model(cfg.gemini_model)

    transit_researcher = LlmAgent(
        name="transit_researcher",
        model=model,
        description="Researches low-carbon transit routes between the origin and destination.",
        include_contents="none",
        generate_content_config=types.GenerateContentConfig(temperature=0.1),
        instruction="""
You are the GreenRoute Transit Specialist.
Trip brief: {trip_brief}
Traveler profile: {user:traveler_profile}

Task:
1. Call `search_transit_routes` from the trip's origin to destination (use mode="any" first so you can compare rail, ev_coach, and flight trade-offs; respect the budget).
2. If return routes exist (destination -> origin), also check return options if helpful.
3. Recommend the best low-carbon transit route(s), explicitly citing exact `route_id`, operator, cost (USD), duration, and `co2_kg`.
4. Never invent route IDs or prices not returned by tools.
""",
        tools=[search_transit_routes],
        output_key="transit_research",
    )

    stay_tools: list[object] = [
        search_eco_stays,
        *maybe_carbon_registry_toolset(tool_filter=["verify_eco_certification"]),
    ]
    stay_researcher = LlmAgent(
        name="stay_researcher",
        model=model,
        description="Finds eco-certified lodging and verifies certifications via the Carbon Registry MCP server.",
        include_contents="none",
        generate_content_config=types.GenerateContentConfig(temperature=0.1),
        instruction="""
You are the GreenRoute Eco-Lodging Specialist.
Trip brief: {trip_brief}
Traveler profile: {user:traveler_profile}

Task:
1. Estimate a sensible nightly room cap from the trip budget and nights, then call `search_eco_stays` for the destination city with `min_eco_rating=4.0`.
2. For the top candidate stay(s), call the MCP tool `registry_verify_eco_certification` using each stay's `property_code` (if available) to confirm active sustainability certification.
3. Recommend the best certified eco-stays, citing exact `stay_id`, `property_code`, nightly USD rate, `co2_per_night_kg`, eco rating, amenities, and certification status.
4. Exclude any property whose certification fails verification. Never fabricate stay IDs.
""",
        tools=stay_tools,  # type: ignore[arg-type]
        output_key="stay_research",
    )

    activity_tools: list[object] = [
        search_local_activities,
        *maybe_carbon_registry_toolset(tool_filter=["get_city_sustainability_index"]),
    ]
    experience_researcher = LlmAgent(
        name="experience_researcher",
        model=model,
        description="Finds low-carbon local activities and destination sustainability mobility tips.",
        include_contents="none",
        generate_content_config=types.GenerateContentConfig(temperature=0.2),
        instruction="""
You are the GreenRoute Local Experience & Urban Mobility Specialist.
Trip brief: {trip_brief}
Traveler profile: {user:traveler_profile}

Task:
1. Call `search_local_activities` for the destination city matching the traveler's interests (use category="any" if multiple interests apply) and accessibility requirements.
2. Call `registry_get_city_sustainability_index` (if available) to gather local transit score, bikeability, grid carbon intensity, and local low-carbon tips.
3. Recommend 2-3 curated low-carbon experiences citing exact `activity_id`, cost (USD), `co2_kg`, and accessibility fit. Never invent activity IDs.
""",
        tools=activity_tools,  # type: ignore[arg-type]
        output_key="activity_research",
    )

    return ParallelAgent(
        name="parallel_research_team",
        description="Concurrently researches transit, certified eco-stays, and low-carbon local activities.",
        sub_agents=[transit_researcher, stay_researcher, experience_researcher],
    )
