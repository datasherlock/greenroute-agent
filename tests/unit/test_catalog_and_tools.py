"""Unit tests for the synthetic SQLite catalog and custom ADK FunctionTools."""

from __future__ import annotations

import pytest

from app.tools.travel_tools import (
    book_itinerary,
    calculate_carbon_footprint,
    needs_booking_approval,
    save_itinerary_artifact,
    search_eco_stays,
    search_local_activities,
    search_transit_routes,
    update_traveler_preferences,
)
from tests.conftest import FakeToolContext


def test_search_transit_routes_sorted_by_lowest_co2(fake_tool_context: FakeToolContext) -> None:
    res = search_transit_routes("London", "Amsterdam", "any", 300.0, fake_tool_context)  # type: ignore[arg-type]
    assert res["status"] == "ok"
    assert res["count"] == 3
    co2_values = [r["co2_kg"] for r in res["routes"]]
    assert co2_values == sorted(co2_values)
    assert res["routes"][0]["mode"] == "rail"
    assert fake_tool_context.state["temp:last_transit_search"]["count"] == 3


def test_search_transit_routes_invalid_budget_and_not_found(
    fake_tool_context: FakeToolContext,
) -> None:
    err = search_transit_routes("London", "Amsterdam", "rail", -10.0, fake_tool_context)  # type: ignore[arg-type]
    assert err["status"] == "error"
    assert err["error_code"] == "INVALID_BUDGET"

    missing = search_transit_routes("Atlantis", "Mars", "rail", 500.0, fake_tool_context)  # type: ignore[arg-type]
    assert missing["status"] == "not_found"
    assert "Amsterdam" in missing["supported_cities"]


def test_search_eco_stays_filters_uncertified_low_rating(
    fake_tool_context: FakeToolContext,
) -> None:
    res = search_eco_stays("Amsterdam", 400.0, 4.0, fake_tool_context)  # type: ignore[arg-type]
    assert res["status"] == "ok"
    stay_ids = {s["stay_id"] for s in res["stays"]}
    assert "ST-AMS-01" in stay_ids
    assert "ST-AMS-02" in stay_ids
    assert "ST-AMS-03" not in stay_ids  # uncertified low-rating property excluded

    bad_rating = search_eco_stays("Amsterdam", 200.0, 7.5, fake_tool_context)  # type: ignore[arg-type]
    assert bad_rating["status"] == "error"
    assert bad_rating["error_code"] == "INVALID_RATING"


def test_search_local_activities_respects_accessibility(fake_tool_context: FakeToolContext) -> None:
    accessible = search_local_activities("Amsterdam", "any", 100.0, True, fake_tool_context)  # type: ignore[arg-type]
    assert accessible["status"] == "ok"
    assert all(a["accessibility_friendly"] for a in accessible["activities"])
    assert accessible["count"] == 2


def test_calculate_carbon_footprint_deterministic_math(fake_tool_context: FakeToolContext) -> None:
    report = calculate_carbon_footprint(
        transit_route_ids=["TR-LON-AMS-01", "TR-AMS-LON-01"],
        stay_id="ST-AMS-01",
        nights=3,
        activity_ids=["AC-AMS-01", "AC-AMS-02"],
        tool_context=fake_tool_context,  # type: ignore[arg-type]
    )
    assert report["status"] == "ok"
    # Transit: 135 + 140 = 275; Stay: 165 * 3 = 495; Activities: 32 + 28 = 60 -> 830.0
    assert report["total_cost_usd"] == 830.0
    # CO2: (6.2 + 6.2) + (4.2 * 3) + (0.8 + 0.2) = 12.4 + 12.6 + 1.0 = 26.0 kg
    assert report["total_co2_kg"] == 26.0
    assert report["daily_co2_kg"] == round(26.0 / 3, 2)
    assert report["carbon_grade"] == "A+"
    assert report["policy_compliant"] is True
    assert report["co2_saved_vs_flight_kg"] > 200.0
    assert fake_tool_context.state["latest_carbon_report"]["total_co2_kg"] == 26.0


def test_calculate_carbon_footprint_rejects_unknown_ids(fake_tool_context: FakeToolContext) -> None:
    bad_route = calculate_carbon_footprint(
        ["TR-DOES-NOT-EXIST"], "ST-AMS-01", 2, [], fake_tool_context
    )  # type: ignore[arg-type]
    assert bad_route["status"] == "error"
    assert bad_route["error_code"] == "UNKNOWN_ROUTE_ID"

    bad_stay = calculate_carbon_footprint(["TR-LON-AMS-01"], "ST-FAKE", 2, [], fake_tool_context)  # type: ignore[arg-type]
    assert bad_stay["status"] == "error"
    assert bad_stay["error_code"] == "UNKNOWN_STAY_ID"

    bad_act = calculate_carbon_footprint(
        ["TR-LON-AMS-01"], "ST-AMS-01", 2, ["AC-FAKE"], fake_tool_context
    )  # type: ignore[arg-type]
    assert bad_act["status"] == "error"
    assert bad_act["error_code"] == "UNKNOWN_ACTIVITY_ID"


def test_update_traveler_preferences_persists_user_scope(
    fake_tool_context: FakeToolContext,
) -> None:
    res = update_traveler_preferences(
        home_city="Seattle",
        budget_tier="Balanced",
        preferred_modes=["rail", "ev_coach"],
        dietary_preferences=["vegetarian"],
        accessibility_needs=["step_free_access"],
        carbon_goal_kg_per_day=20.0,
        tool_context=fake_tool_context,  # type: ignore[arg-type]
    )
    assert res["status"] == "ok"
    saved = fake_tool_context.state["user:traveler_profile"]
    assert saved["home_city"] == "Seattle"
    assert saved["budget_tier"] == "balanced"
    assert saved["carbon_goal_kg_per_day"] == 20.0

    bad = update_traveler_preferences(
        "Seattle", "ultra-luxury", [], [], [], 20.0, fake_tool_context
    )  # type: ignore[arg-type]
    assert bad["status"] == "error"
    assert bad["error_code"] == "INVALID_BUDGET_TIER"


@pytest.mark.asyncio
async def test_save_itinerary_artifact_and_fallback(fake_tool_context: FakeToolContext) -> None:
    res = await save_itinerary_artifact(
        "London to Amsterdam Eco Plan", "# Day 1\nEuroGreen Rail", fake_tool_context
    )  # type: ignore[arg-type]
    assert res["status"] == "ok"
    assert res["filename"] == "itinerary_london_to_amsterdam_eco_plan.md"
    assert res["version"] == 0
    assert res["storage"] == "artifact_service"

    # Second save increments artifact version
    res2 = await save_itinerary_artifact(
        "London to Amsterdam Eco Plan", "# Day 1\nUpdated", fake_tool_context
    )  # type: ignore[arg-type]
    assert res2["version"] == 1

    # Fallback when no ArtifactService is attached
    fake_tool_context.raise_on_artifact = True
    fallback = await save_itinerary_artifact("Fallback Plan", "# Plan", fake_tool_context)  # type: ignore[arg-type]
    assert fallback["storage"] == "session_state_fallback"


def test_booking_and_conditional_hitl_approval(fake_tool_context: FakeToolContext) -> None:
    # Low-cost & low-CO2 -> no confirmation required
    assert needs_booking_approval(total_cost_usd=250.0, carbon_kg=18.0) is False
    # Above default $500 threshold -> confirmation required
    assert needs_booking_approval(total_cost_usd=650.0, carbon_kg=18.0) is True
    # Above 80 kg CO2 -> confirmation required even if cheap
    assert needs_booking_approval(total_cost_usd=200.0, carbon_kg=95.0) is True

    receipt_res = book_itinerary("ITIN-AMS-001", 420.0, 26.0, "Alex Rivera", fake_tool_context)  # type: ignore[arg-type]
    assert receipt_res["status"] == "ok"
    assert receipt_res["receipt"]["booking_ref"].startswith("GR-")
    assert fake_tool_context.state["last_booking_receipt"]["status"] == "confirmed"
