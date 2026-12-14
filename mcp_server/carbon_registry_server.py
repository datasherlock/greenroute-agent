"""Synthetic Eco-Certification & Carbon Offset Registry MCP Server.

Runs over stdio so ADK's `McpToolset` can connect locally or inside containers with
zero external API keys. Compatible with both `mcp>=2.0` (`MCPServer`) and `mcp<2.0` (`FastMCP`).
"""

import importlib
from typing import Any


def _create_mcp_server(name: str) -> Any:
    """Create an MCP server compatible with both mcp>=2.0 (`MCPServer`) and mcp<2.0 (`FastMCP`)."""
    try:
        from mcp.server.mcpserver import MCPServer

        return MCPServer(name)
    except ImportError:  # pragma: no cover - fallback for mcp 1.x environments
        fastmcp_mod = importlib.import_module("mcp.server.fastmcp")
        return fastmcp_mod.FastMCP(name)


mcp = _create_mcp_server("greenroute-carbon-registry")

CERTIFICATIONS: dict[str, dict[str, Any]] = {
    "ECO-AMS-101": {
        "property_code": "ECO-AMS-101",
        "certified": True,
        "standard": "GreenKey Platinum",
        "renewable_energy_pct": 100,
        "valid_until": "2028-12-31",
        "audit_notes": "100% rooftop solar + district heat recovery.",
    },
    "ECO-AMS-202": {
        "property_code": "ECO-AMS-202",
        "certified": True,
        "standard": "EU Ecolabel Gold",
        "renewable_energy_pct": 92,
        "valid_until": "2027-09-30",
        "audit_notes": "Cross-laminated timber construction with geothermal HVAC.",
    },
    "STD-AMS-999": {
        "property_code": "STD-AMS-999",
        "certified": False,
        "standard": "None",
        "renewable_energy_pct": 18,
        "valid_until": None,
        "audit_notes": "Property failed 2026 energy intensity threshold audit.",
    },
    "ECO-PAR-101": {
        "property_code": "ECO-PAR-101",
        "certified": True,
        "standard": "Clef Verte Platinum",
        "renewable_energy_pct": 100,
        "valid_until": "2028-06-30",
        "audit_notes": "100% certified green electricity and zero single-use plastics.",
    },
    "ECO-PAR-202": {
        "property_code": "ECO-PAR-202",
        "certified": True,
        "standard": "EU Ecolabel Silver",
        "renewable_energy_pct": 85,
        "valid_until": "2027-11-30",
        "audit_notes": "Solar hot water and composting kitchen program.",
    },
    "ECO-PDX-101": {
        "property_code": "ECO-PDX-101",
        "certified": True,
        "standard": "LEED Zero Carbon",
        "renewable_energy_pct": 100,
        "valid_until": "2029-01-31",
        "audit_notes": "100% Pacific Northwest hydro power + heat pump retrofit.",
    },
    "ECO-PDX-202": {
        "property_code": "ECO-PDX-202",
        "certified": True,
        "standard": "Green Seal Gold",
        "renewable_energy_pct": 95,
        "valid_until": "2028-03-31",
        "audit_notes": "High-density low-energy pods with complimentary transit pass.",
    },
    "ECO-YVR-101": {
        "property_code": "ECO-YVR-101",
        "certified": True,
        "standard": "LEED Platinum",
        "renewable_energy_pct": 98,
        "valid_until": "2028-08-31",
        "audit_notes": "Mass-timber construction powered by BC hydro.",
    },
    "ECO-KYO-101": {
        "property_code": "ECO-KYO-101",
        "certified": True,
        "standard": "Japan Eco-Mark Gold",
        "renewable_energy_pct": 96,
        "valid_until": "2028-10-31",
        "audit_notes": "Passive architectural cooling + solar thermal water.",
    },
    "ECO-KYO-202": {
        "property_code": "ECO-KYO-202",
        "certified": True,
        "standard": "GreenKey Silver",
        "renewable_energy_pct": 88,
        "valid_until": "2027-12-31",
        "audit_notes": "Low-waste community guesthouse near electric tram stop.",
    },
}

OFFSET_PROJECTS: tuple[dict[str, Any], ...] = (
    {
        "project_id": "OFF-EU-001",
        "name": "North Sea Peatland & Seagrass Restoration",
        "region": "Europe",
        "registry": "Gold Standard (Synthetic)",
        "price_per_ton_usd": 24.0,
        "permanence_years": 100,
    },
    {
        "project_id": "OFF-NA-002",
        "name": "Cascadia Old-Growth Reforestation Corridor",
        "region": "North America",
        "registry": "Verra VCS (Synthetic)",
        "price_per_ton_usd": 22.0,
        "permanence_years": 80,
    },
    {
        "project_id": "OFF-APAC-003",
        "name": "Kyushu Geothermal Microgrid Transition",
        "region": "Asia-Pacific",
        "registry": "Gold Standard (Synthetic)",
        "price_per_ton_usd": 26.0,
        "permanence_years": 50,
    },
)

CITY_SUSTAINABILITY_INDEX: dict[str, dict[str, Any]] = {
    "amsterdam": {
        "city": "Amsterdam",
        "transit_score": 96,
        "bikeability_score": 99,
        "grid_carbon_g_co2_per_kwh": 210,
        "low_carbon_tip": "Use OVpay contactless tram/metro and rent an e-bike or city bicycle.",
    },
    "paris": {
        "city": "Paris",
        "transit_score": 97,
        "bikeability_score": 89,
        "grid_carbon_g_co2_per_kwh": 56,
        "low_carbon_tip": "Metro and RER run on France's ultra-low-carbon nuclear/renewable grid.",
    },
    "portland": {
        "city": "Portland",
        "transit_score": 86,
        "bikeability_score": 93,
        "grid_carbon_g_co2_per_kwh": 145,
        "low_carbon_tip": "Use MAX Light Rail and BIKETOWN e-bikes along the Willamette greenways.",
    },
    "vancouver": {
        "city": "Vancouver",
        "transit_score": 90,
        "bikeability_score": 91,
        "grid_carbon_g_co2_per_kwh": 22,
        "low_carbon_tip": "SkyTrain and trolleybuses run on ~98% hydroelectric power.",
    },
    "kyoto": {
        "city": "Kyoto",
        "transit_score": 94,
        "bikeability_score": 88,
        "grid_carbon_g_co2_per_kwh": 320,
        "low_carbon_tip": "Combine municipal subway lines with Kamo River bike lanes to avoid bus congestion.",
    },
    "london": {
        "city": "London",
        "transit_score": 95,
        "bikeability_score": 82,
        "grid_carbon_g_co2_per_kwh": 165,
        "low_carbon_tip": "Use Elizabeth Line, Tube, and Santander Cycles with contactless fare capping.",
    },
}


@mcp.tool()
def verify_eco_certification(property_code: str) -> dict[str, Any]:
    """Verify whether a lodging property holds an active sustainability certification.

    Args:
        property_code: Registry code from `search_eco_stays` (e.g., "ECO-AMS-101").

    Returns:
        Certification validity, standard name, renewable energy percentage, and audit notes.
    """
    code = property_code.strip().upper()
    record = CERTIFICATIONS.get(code)
    if record is None:
        return {
            "status": "not_found",
            "property_code": code,
            "certified": False,
            "message": f"No eco-certification record found for property_code '{code}'.",
        }
    return {"status": "ok", **record}


@mcp.tool()
def get_carbon_offset_projects(region: str, max_price_per_ton_usd: float) -> dict[str, Any]:
    """List verified synthetic carbon offset projects for residual trip emissions.

    Args:
        region: Target region ("Europe", "North America", "Asia-Pacific", or "any").
        max_price_per_ton_usd: Maximum acceptable offset cost per metric ton CO2e in USD.

    Returns:
        Matching offset projects with registry metadata and permanence horizon.
    """
    if max_price_per_ton_usd <= 0:
        return {
            "status": "error",
            "message": "max_price_per_ton_usd must be positive.",
            "projects": [],
        }
    region_norm = region.strip().lower()
    matches = [
        p
        for p in OFFSET_PROJECTS
        if float(p["price_per_ton_usd"]) <= max_price_per_ton_usd
        and (region_norm in {"", "any"} or str(p["region"]).lower() == region_norm)
    ]
    return {"status": "ok", "count": len(matches), "projects": matches}


@mcp.tool()
def get_city_sustainability_index(city: str) -> dict[str, Any]:
    """Retrieve transit score, bikeability, and electricity grid carbon intensity for a city.

    Args:
        city: Destination city name (e.g., "Amsterdam", "Portland", "Kyoto").

    Returns:
        City sustainability metrics and local low-carbon mobility guidance.
    """
    key = city.strip().lower()
    record = CITY_SUSTAINABILITY_INDEX.get(key)
    if record is None:
        return {
            "status": "not_found",
            "city": city,
            "message": f"City '{city}' is not indexed in the synthetic sustainability registry.",
            "indexed_cities": sorted(v["city"] for v in CITY_SUSTAINABILITY_INDEX.values()),
        }
    return {"status": "ok", **record}


def main() -> None:
    """Run the Carbon Registry MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
