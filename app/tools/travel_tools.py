"""Typed ADK FunctionTools for sustainable trip search, carbon math, artifacts, and bookings.

Note: Do not enable PEP 563 postponed annotations (`from __future__ import annotations`)
in this module so ADK inspects concrete runtime parameter types accurately.
"""

import re
from typing import Any

from google.adk.tools import FunctionTool, ToolContext
from google.genai import types

from app.config import get_settings
from app.data.catalog import (
    BASELINE_CAR_CO2_PER_KM,
    BASELINE_FLIGHT_CO2_PER_KM,
    OFFSET_USD_PER_TON,
    get_catalog_repository,
)


def search_transit_routes(
    origin: str,
    destination: str,
    mode: str,
    max_budget_usd: float,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Search low-carbon transit routes between two cities.

    Use this tool to compare rail, electric coach, and flight options by cost,
    duration, and CO2 emissions. Results are sorted from lowest to highest CO2.

    Args:
        origin: Departure city name (e.g., "London", "Seattle", "Tokyo").
        destination: Arrival city name (e.g., "Amsterdam", "Portland", "Kyoto").
        mode: Preferred transit mode ("rail", "ev_coach", "flight", or "any").
        max_budget_usd: Maximum one-way ticket price in USD.

    Returns:
        A dictionary with `status`, `routes` list, and `supported_cities` if no match.
    """
    if max_budget_usd <= 0:
        return {
            "status": "error",
            "error_code": "INVALID_BUDGET",
            "message": "max_budget_usd must be greater than zero.",
        }

    repo = get_catalog_repository()
    routes = repo.search_transit(
        origin=origin,
        destination=destination,
        mode=mode,
        max_budget_usd=max_budget_usd,
    )
    if not routes:
        return {
            "status": "not_found",
            "message": (
                f"No {mode} routes found from '{origin}' to '{destination}' under ${max_budget_usd:.2f}."
            ),
            "supported_cities": repo.list_supported_cities(),
            "routes": [],
        }

    tool_context.state["temp:last_transit_search"] = {
        "origin": origin,
        "destination": destination,
        "count": len(routes),
    }
    return {
        "status": "ok",
        "count": len(routes),
        "routes": routes,
    }


def search_eco_stays(
    city: str,
    max_nightly_usd: float,
    min_eco_rating: float,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Search eco-certified hotels, lodges, and hostels in a destination city.

    Args:
        city: Destination city name (e.g., "Amsterdam", "Portland", "Paris", "Kyoto").
        max_nightly_usd: Maximum nightly room rate in USD.
        min_eco_rating: Minimum eco rating between 1.0 and 5.0 (recommend 4.0+).

    Returns:
        A dictionary with `status`, `stays` list (including `property_code` for certification checks).
    """
    if max_nightly_usd <= 0:
        return {
            "status": "error",
            "error_code": "INVALID_BUDGET",
            "message": "max_nightly_usd must be greater than zero.",
        }
    if not (0.0 <= min_eco_rating <= 5.0):
        return {
            "status": "error",
            "error_code": "INVALID_RATING",
            "message": "min_eco_rating must be between 0.0 and 5.0.",
        }

    repo = get_catalog_repository()
    stays = repo.search_stays(
        city=city,
        max_nightly_usd=max_nightly_usd,
        min_eco_rating=min_eco_rating,
    )
    if not stays:
        return {
            "status": "not_found",
            "message": (
                f"No stays found in '{city}' under ${max_nightly_usd:.2f}/night "
                f"with eco_rating >= {min_eco_rating:.1f}."
            ),
            "supported_cities": repo.list_supported_cities(),
            "stays": [],
        }

    tool_context.state["temp:last_stay_search"] = {"city": city, "count": len(stays)}
    return {
        "status": "ok",
        "count": len(stays),
        "stays": stays,
    }


def search_local_activities(
    city: str,
    category: str,
    max_cost_usd: float,
    require_accessible: bool,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Search low-carbon local activities, tours, and dining experiences in a city.

    Args:
        city: Destination city name.
        category: Category filter ("culture", "cycling", "food", "museums", "nature", or "any").
        max_cost_usd: Maximum per-activity cost in USD.
        require_accessible: Set true if step-free / mobility-accessible venues are required.

    Returns:
        A dictionary containing `status` and matching `activities`.
    """
    if max_cost_usd < 0:
        return {
            "status": "error",
            "error_code": "INVALID_BUDGET",
            "message": "max_cost_usd cannot be negative.",
        }

    repo = get_catalog_repository()
    activities = repo.search_activities(
        city=city,
        category=category,
        max_cost_usd=max_cost_usd,
        require_accessible=require_accessible,
    )
    if not activities:
        return {
            "status": "not_found",
            "message": f"No activities found in '{city}' for category='{category}'.",
            "activities": [],
        }

    tool_context.state["temp:last_activity_search"] = {"city": city, "count": len(activities)}
    return {
        "status": "ok",
        "count": len(activities),
        "activities": activities,
    }


def calculate_carbon_footprint(
    transit_route_ids: list[str],
    stay_id: str,
    nights: int,
    activity_ids: list[str],
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Deterministically calculate total cost, CO2 emissions, savings vs. baseline, and carbon grade.

    Always call this tool before finalizing or auditing an itinerary so cost and carbon
    numbers are grounded in deterministic math rather than mental estimates.

    Args:
        transit_route_ids: List of selected transit `route_id` strings (e.g., ["TR-LON-AMS-01"]).
        stay_id: Selected accommodation `stay_id` string (e.g., "ST-AMS-01").
        nights: Number of overnight stays (positive integer).
        activity_ids: List of selected `activity_id` strings.

    Returns:
        Detailed cost breakdown, carbon breakdown (kg CO2e), baseline savings, offset cost, and grade.
    """
    if nights < 1:
        return {
            "status": "error",
            "error_code": "INVALID_NIGHTS",
            "message": "nights must be at least 1.",
        }

    repo = get_catalog_repository()
    routes = repo.get_transit_by_ids(transit_route_ids)
    found_route_ids = {r["route_id"] for r in routes}
    missing_routes = [rid for rid in transit_route_ids if rid not in found_route_ids]
    if missing_routes:
        return {
            "status": "error",
            "error_code": "UNKNOWN_ROUTE_ID",
            "message": f"Unknown transit route IDs: {missing_routes}",
        }

    stay = repo.get_stay_by_id(stay_id)
    if stay is None:
        return {
            "status": "error",
            "error_code": "UNKNOWN_STAY_ID",
            "message": f"Unknown stay_id: '{stay_id}'.",
        }

    activities = repo.get_activities_by_ids(activity_ids)
    found_act_ids = {a["activity_id"] for a in activities}
    missing_acts = [aid for aid in activity_ids if aid not in found_act_ids]
    if missing_acts:
        return {
            "status": "error",
            "error_code": "UNKNOWN_ACTIVITY_ID",
            "message": f"Unknown activity IDs: {missing_acts}",
        }

    transit_cost = sum(float(r["price_usd"]) for r in routes)
    transit_co2 = sum(float(r["co2_kg"]) for r in routes)
    total_distance_km = sum(float(r["distance_km"]) for r in routes)

    stay_cost = float(stay["nightly_usd"]) * nights
    stay_co2 = float(stay["co2_per_night_kg"]) * nights

    activity_cost = sum(float(a["cost_usd"]) for a in activities)
    activity_co2 = sum(float(a["co2_kg"]) for a in activities)

    total_cost_usd = round(transit_cost + stay_cost + activity_cost, 2)
    total_co2_kg = round(transit_co2 + stay_co2 + activity_co2, 2)
    daily_co2_kg = round(total_co2_kg / nights, 2)

    baseline_flight_co2 = round(total_distance_km * BASELINE_FLIGHT_CO2_PER_KM + (nights * 22.0), 2)
    baseline_car_co2 = round(total_distance_km * BASELINE_CAR_CO2_PER_KM + (nights * 22.0), 2)
    savings_vs_flight_kg = round(max(0.0, baseline_flight_co2 - total_co2_kg), 2)
    savings_pct = (
        round((savings_vs_flight_kg / baseline_flight_co2) * 100.0, 1)
        if baseline_flight_co2 > 0
        else 0.0
    )
    offset_cost_usd = round((total_co2_kg / 1000.0) * OFFSET_USD_PER_TON, 2)

    if daily_co2_kg <= 12.0:
        carbon_grade = "A+"
    elif daily_co2_kg <= 20.0:
        carbon_grade = "A"
    elif daily_co2_kg <= 35.0:
        carbon_grade = "B"
    elif daily_co2_kg <= 60.0:
        carbon_grade = "C"
    else:
        carbon_grade = "D"

    max_daily = float(
        tool_context.state.get(
            "app:max_daily_co2_kg",
            get_settings().max_daily_co2_kg,
        )
    )
    policy_compliant = daily_co2_kg <= max_daily and float(stay["eco_rating"]) >= 4.0

    report = {
        "status": "ok",
        "breakdown": {
            "transit_cost_usd": round(transit_cost, 2),
            "transit_co2_kg": round(transit_co2, 2),
            "stay_cost_usd": round(stay_cost, 2),
            "stay_co2_kg": round(stay_co2, 2),
            "stay_eco_rating": float(stay["eco_rating"]),
            "activity_cost_usd": round(activity_cost, 2),
            "activity_co2_kg": round(activity_co2, 2),
        },
        "total_cost_usd": total_cost_usd,
        "total_co2_kg": total_co2_kg,
        "daily_co2_kg": daily_co2_kg,
        "carbon_grade": carbon_grade,
        "baseline_flight_co2_kg": baseline_flight_co2,
        "baseline_car_co2_kg": baseline_car_co2,
        "co2_saved_vs_flight_kg": savings_vs_flight_kg,
        "co2_reduction_pct": savings_pct,
        "offset_cost_usd": offset_cost_usd,
        "policy_compliant": policy_compliant,
        "policy_max_daily_co2_kg": max_daily,
    }
    tool_context.state["latest_carbon_report"] = report
    return report


def update_traveler_preferences(
    home_city: str,
    budget_tier: str,
    preferred_modes: list[str],
    dietary_preferences: list[str],
    accessibility_needs: list[str],
    carbon_goal_kg_per_day: float,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Save persistent traveler preferences into user-scoped session state.

    Preferences stored under the `user:` prefix persist across sessions when using a
    database or managed Vertex AI session backend and are also captured into long-term
    memory after the turn completes.

    Args:
        home_city: Traveler's primary departure city.
        budget_tier: One of "budget", "balanced", or "comfort".
        preferred_modes: List of preferred transit modes (e.g., ["rail", "ev_coach"]).
        dietary_preferences: Dietary preferences (e.g., ["vegetarian", "gluten_free"]).
        accessibility_needs: Accessibility needs (e.g., ["step_free_access"]).
        carbon_goal_kg_per_day: Personal daily CO2 target in kg CO2e.

    Returns:
        Confirmation dict containing the updated `traveler_profile`.
    """
    normalized_tier = budget_tier.strip().lower()
    if normalized_tier not in {"budget", "balanced", "comfort"}:
        return {
            "status": "error",
            "error_code": "INVALID_BUDGET_TIER",
            "message": "budget_tier must be one of: 'budget', 'balanced', 'comfort'.",
        }
    if carbon_goal_kg_per_day <= 0:
        return {
            "status": "error",
            "error_code": "INVALID_CARBON_GOAL",
            "message": "carbon_goal_kg_per_day must be positive.",
        }

    profile = {
        "home_city": home_city.strip() or "Unspecified",
        "budget_tier": normalized_tier,
        "preferred_modes": [m.strip().lower() for m in preferred_modes if m.strip()],
        "dietary_preferences": [d.strip().lower() for d in dietary_preferences if d.strip()],
        "accessibility_needs": [a.strip().lower() for a in accessibility_needs if a.strip()],
        "carbon_goal_kg_per_day": round(carbon_goal_kg_per_day, 2),
    }
    tool_context.state["user:traveler_profile"] = profile
    return {"status": "ok", "traveler_profile": profile}


async def save_itinerary_artifact(
    title: str,
    markdown_content: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Save a finalized trip itinerary as a versioned ADK Markdown artifact.

    Offloading full itinerary reports to the ArtifactService keeps conversation history
    compact while preserving downloadable, versioned travel plans.

    Args:
        title: Short descriptive title (e.g., "London to Amsterdam 3-Night Eco Plan").
        markdown_content: Full Markdown itinerary document.

    Returns:
        Artifact metadata including `filename`, `version`, and `bytes_written`.
    """
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:48] or "itinerary"
    filename = f"itinerary_{slug}.md"
    payload = markdown_content.encode("utf-8")
    part = types.Part(
        inline_data=types.Blob(mime_type="text/markdown", data=payload),
    )

    try:
        version = await tool_context.save_artifact(filename=filename, artifact=part)
    except ValueError:
        # ArtifactService may not be attached in minimal unit runners; store fallback pointer.
        tool_context.state["final_artifact_name"] = filename
        tool_context.state["final_artifact_fallback_markdown"] = markdown_content
        return {
            "status": "ok",
            "filename": filename,
            "version": 0,
            "bytes_written": len(payload),
            "storage": "session_state_fallback",
        }

    tool_context.state["final_artifact_name"] = filename
    return {
        "status": "ok",
        "filename": filename,
        "version": version,
        "bytes_written": len(payload),
        "storage": "artifact_service",
    }


def needs_booking_approval(
    itinerary_id: str = "",
    total_cost_usd: float = 0.0,
    carbon_kg: float = 0.0,
    traveler_name: str = "",
    **kwargs: Any,
) -> bool:
    """Conditional HITL confirmation predicate for `book_itinerary`.

    Requires explicit human confirmation when a booking exceeds the configured
    USD approval threshold OR exceeds a high carbon threshold (> 80 kg CO2e).
    """
    _ = (itinerary_id, traveler_name, kwargs)
    threshold = get_settings().booking_approval_threshold_usd
    return float(total_cost_usd) >= threshold or float(carbon_kg) > 80.0


def book_itinerary(
    itinerary_id: str,
    total_cost_usd: float,
    carbon_kg: float,
    traveler_name: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Commit a synthetic eco-travel reservation after explicit traveler readiness.

    High-value bookings (>= configured USD threshold) or high-emission trips (>80 kg CO2e)
    automatically trigger ADK's Human-in-the-Loop confirmation gate before execution.

    Args:
        itinerary_id: Identifier of the audited itinerary to book.
        total_cost_usd: Verified total cost in USD.
        carbon_kg: Verified total trip emissions in kg CO2e.
        traveler_name: Synthetic traveler name for the reservation receipt.

    Returns:
        Booking confirmation dictionary with `booking_ref` and `status`.
    """
    if total_cost_usd <= 0:
        return {
            "status": "error",
            "error_code": "INVALID_COST",
            "message": "total_cost_usd must be positive.",
        }
    if not traveler_name.strip():
        return {
            "status": "error",
            "error_code": "MISSING_TRAVELER",
            "message": "traveler_name cannot be empty.",
        }

    repo = get_catalog_repository()
    receipt = repo.create_booking(
        itinerary_id=itinerary_id.strip(),
        traveler_name=traveler_name.strip(),
        total_cost_usd=total_cost_usd,
        carbon_kg=carbon_kg,
    )
    tool_context.state["last_booking_receipt"] = receipt
    return {"status": "ok", "receipt": receipt}


book_itinerary_tool = FunctionTool(
    book_itinerary,
    require_confirmation=needs_booking_approval,
)
