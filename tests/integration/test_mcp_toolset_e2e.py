"""Integration tests exercising the real Carbon Registry MCP server via ADK McpToolset."""

from __future__ import annotations

import json

import pytest

from app.tools.mcp_client import build_carbon_registry_toolset


@pytest.mark.asyncio
async def test_mcp_toolset_discovers_and_executes_registry_tools() -> None:
    toolset = build_carbon_registry_toolset(
        tool_filter=["verify_eco_certification", "get_city_sustainability_index"]
    )
    try:
        tools = await toolset.get_tools_with_prefix()
        tool_names = {t.name for t in tools}
        assert tool_names == {
            "registry_verify_eco_certification",
            "registry_get_city_sustainability_index",
        }

        verify_tool = next(t for t in tools if t.name == "registry_verify_eco_certification")
        raw_result = await verify_tool.run_async(
            args={"property_code": "ECO-AMS-101"},
            tool_context=None,  # type: ignore[arg-type]
        )
        serialized = json.dumps(raw_result, default=str)
        assert "GreenKey Platinum" in serialized
        assert "100" in serialized
    finally:
        await toolset.close()
