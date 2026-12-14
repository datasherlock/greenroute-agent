"""Shared pytest fixtures for GreenRoute unit, integration, and eval tests."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from google.genai import types

from app.data.catalog import TravelCatalogRepository, set_catalog_repository


@dataclass
class FakeToolContext:
    """Lightweight test double implementing the ToolContext attributes used by tools/plugins."""

    state: dict[str, Any] = field(default_factory=dict)
    invocation_id: str = "inv-test-001"
    agent_name: str = "test_agent"
    saved_artifacts: dict[str, list[types.Part]] = field(default_factory=dict)
    raise_on_artifact: bool = False

    async def save_artifact(self, filename: str, artifact: types.Part) -> int:
        if self.raise_on_artifact:
            raise ValueError("ArtifactService not configured")
        versions = self.saved_artifacts.setdefault(filename, [])
        versions.append(artifact)
        return len(versions) - 1

    async def load_artifact(self, filename: str, version: int | None = None) -> types.Part | None:
        versions = self.saved_artifacts.get(filename)
        if not versions:
            return None
        return versions[-1] if version is None else versions[version]


@dataclass
class FakeCallbackContext:
    """Lightweight test double implementing CallbackContext attributes for callbacks/plugins."""

    state: dict[str, Any] = field(default_factory=dict)
    invocation_id: str = "inv-cb-001"
    agent_name: str = "greenroute_coordinator"
    memory_saves: int = 0
    raise_value_error_on_memory: bool = False

    async def add_session_to_memory(self) -> None:
        if self.raise_value_error_on_memory:
            raise ValueError("MemoryService not configured")
        self.memory_saves += 1


@pytest.fixture(autouse=True)
def isolated_catalog() -> Iterator[TravelCatalogRepository]:
    """Give every test a clean in-memory SQLite synthetic travel catalog."""
    repo = TravelCatalogRepository(":memory:")
    set_catalog_repository(repo)
    yield repo
    set_catalog_repository(None)
    repo.close()


@pytest.fixture
def fake_tool_context() -> FakeToolContext:
    """Fresh FakeToolContext with default policy state."""
    return FakeToolContext(state={"app:max_daily_co2_kg": 35.0})


@pytest.fixture
def fake_callback_context() -> FakeCallbackContext:
    """Fresh FakeCallbackContext."""
    return FakeCallbackContext()
