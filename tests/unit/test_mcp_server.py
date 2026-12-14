"""Unit tests for the standalone synthetic Carbon Registry MCP Server."""

from __future__ import annotations

from mcp_server.carbon_registry_server import (
    get_carbon_offset_projects,
    get_city_sustainability_index,
    verify_eco_certification,
)


def test_verify_eco_certification_states() -> None:
    valid = verify_eco_certification("eco-ams-101")
    assert valid["status"] == "ok"
    assert valid["certified"] is True
    assert valid["renewable_energy_pct"] == 100

    failed = verify_eco_certification("STD-AMS-999")
    assert failed["status"] == "ok"
    assert failed["certified"] is False

    missing = verify_eco_certification("UNKNOWN-000")
    assert missing["status"] == "not_found"
    assert missing["certified"] is False


def test_get_carbon_offset_projects_filtering() -> None:
    europe = get_carbon_offset_projects("Europe", 30.0)
    assert europe["status"] == "ok"
    assert europe["count"] == 1
    assert europe["projects"][0]["project_id"] == "OFF-EU-001"

    all_cheap = get_carbon_offset_projects("any", 25.0)
    assert all_cheap["count"] == 2

    invalid = get_carbon_offset_projects("any", 0.0)
    assert invalid["status"] == "error"


def test_get_city_sustainability_index() -> None:
    pdx = get_city_sustainability_index("Portland")
    assert pdx["status"] == "ok"
    assert pdx["bikeability_score"] >= 90

    unknown = get_city_sustainability_index("Narnia")
    assert unknown["status"] == "not_found"
    assert "Amsterdam" in unknown["indexed_cities"]
