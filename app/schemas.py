"""Pydantic v2 domain models and structured LLM output schemas."""

from typing import Literal

from pydantic import BaseModel, Field


class TripBrief(BaseModel):
    """Normalized trip requirements extracted by the intake agent."""

    origin: str = Field(description="Departure city name (e.g., 'London', 'Seattle').")
    destination: str = Field(description="Destination city name (e.g., 'Amsterdam', 'Portland').")
    nights: int = Field(ge=1, le=30, description="Number of overnight stays.")
    budget_usd: float = Field(ge=1.0, description="Maximum total trip budget in USD.")
    max_co2_kg: float = Field(
        ge=1.0,
        description="Maximum acceptable total carbon footprint in kg CO2e.",
    )
    interests: list[str] = Field(
        default_factory=list,
        description="Traveler interests (e.g., 'cycling', 'food', 'museums', 'nature').",
    )
    dietary_or_accessibility_notes: str = Field(
        default="none",
        description="Dietary restrictions, accessibility requirements, or comfort constraints.",
    )
    preferred_transit_modes: list[str] = Field(
        default_factory=lambda: ["rail", "ev_coach"],
        description="Preferred low-carbon transit modes.",
    )


class SustainabilityAudit(BaseModel):
    """Structured quality and policy verdict emitted by the sustainability auditor."""

    grade: Literal["pass", "fail"] = Field(
        description="'pass' only when budget, CO2 ceiling, eco-certification, and completeness all pass."
    )
    score: int = Field(
        ge=0,
        le=100,
        description="Composite sustainability and feasibility score from 0 to 100.",
    )
    estimated_cost_usd: float = Field(
        ge=0,
        description="Verified total estimated trip cost in USD from tool calculations.",
    )
    estimated_co2_kg: float = Field(
        ge=0,
        description="Verified total carbon footprint in kg CO2e from tool calculations.",
    )
    violations: list[str] = Field(
        default_factory=list,
        description="Concrete policy or constraint violations. Empty list when grade is 'pass'.",
    )
    revision_instructions: str = Field(
        default="",
        description="Actionable instructions for the architect to fix violations on the next iteration.",
    )


class TravelerProfile(BaseModel):
    """Persistent user-scoped preferences stored under `user:traveler_profile`."""

    home_city: str = Field(default="Unspecified")
    budget_tier: Literal["budget", "balanced", "comfort"] = Field(default="balanced")
    preferred_modes: list[str] = Field(default_factory=lambda: ["rail", "ev_coach"])
    dietary_preferences: list[str] = Field(default_factory=list)
    accessibility_needs: list[str] = Field(default_factory=list)
    carbon_goal_kg_per_day: float = Field(default=30.0, gt=0)


class Feedback(BaseModel):
    """User feedback payload recorded via the FastAPI `/feedback` endpoint."""

    score: int = Field(ge=1, le=5, description="User rating from 1 (poor) to 5 (excellent).")
    text: str | None = Field(default=None, max_length=2000, description="Optional feedback text.")
    invocation_id: str | None = Field(default=None, description="ADK invocation identifier.")
    session_id: str | None = Field(default=None, description="ADK session identifier.")
    user_id: str = Field(default="anonymous", description="Pseudonymous user identifier.")
    log_type: Literal["feedback"] = Field(default="feedback")
    service_name: str = Field(default="greenroute-agent")
