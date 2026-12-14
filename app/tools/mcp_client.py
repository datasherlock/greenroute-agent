"""ADK McpToolset factory connecting to the local synthetic Carbon Registry MCP server."""

import sys
from pathlib import Path

from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from app.config import get_settings


def build_carbon_registry_toolset(
    tool_filter: list[str] | None = None,
) -> McpToolset:
    """Create an ADK `McpToolset` targeting the local Python Carbon Registry MCP server.

    Uses `sys.executable` and an absolute script path so it works reliably across
    local `uv` virtual environments, pytest, and Docker containers without Node.js.
    """
    server_script = (
        Path(__file__).resolve().parent.parent.parent / "mcp_server" / "carbon_registry_server.py"
    )
    return McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=[str(server_script)],
            ),
            timeout=15.0,
        ),
        tool_filter=tool_filter,
        tool_name_prefix="registry",
    )


def maybe_carbon_registry_toolset(
    tool_filter: list[str] | None = None,
) -> list[McpToolset]:
    """Return the Carbon Registry `McpToolset` when enabled via configuration."""
    if not get_settings().enable_mcp_toolset:
        return []
    return [build_carbon_registry_toolset(tool_filter=tool_filter)]
