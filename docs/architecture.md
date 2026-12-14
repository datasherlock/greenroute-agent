# GreenRoute Architecture Deep Dive

This document details the engineering decisions behind GreenRoute across tool design, context/memory management, multi-agent orchestration, observability, and cloud deployment.

---

## 1. Multi-Agent Execution Sequence

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Guard as SafetyGuardrailPlugin
    participant Obs as ObservabilityPlugin
    participant Coord as greenroute_coordinator
    participant Intake as intake_agent
    participant Par as parallel_research_team
    participant MCP as Carbon Registry MCP
    participant Loop as plan_and_audit_loop
    participant Gate as AuditGateAgent (Python)
    participant Pub as report_publisher

    User->>Guard: Trip request
    Guard->>Obs: Screen prompt injection (pass)
    Obs->>Coord: before_agent_callback (4-scope state init) + PreloadMemoryTool
    Coord->>Intake: Delegate to trip_planning_pipeline
    Intake-->>Coord: state["trip_brief"] (Pydantic TripBrief)

    par Isolated Concurrent Research (include_contents="none")
        Par->>Par: transit_researcher -> state["transit_research"]
        Par->>MCP: stay_researcher -> search_eco_stays + registry_verify_eco_certification
        Par->>MCP: experience_researcher -> search_local_activities + registry_get_city_sustainability_index
    end

    loop Up to max_iterations=3
        Loop->>Loop: itinerary_architect -> calculate_carbon_footprint() -> state["draft_itinerary"]
        Loop->>Loop: sustainability_auditor -> Pydantic SustainabilityAudit -> state["audit_result"]
        Loop->>Gate: Deterministic grade/score/violations check
        alt grade == "pass" and score >= 80 and violations == []
            Gate-->>Loop: EventActions(escalate=True) -> Exit loop
        else Policy violation detected
            Gate-->>Loop: Continue iteration with revision_instructions
        end
    end

    Loop->>Pub: Hand off audited itinerary
    Pub->>Pub: save_itinerary_artifact() -> versioned Markdown Artifact
    Pub-->>User: Concise summary + verified CO2e savings + artifact ref
    Coord->>Coord: after_agent_callback -> add_session_to_memory()
```

---

## 2. State & Memory Model

GreenRoute intentionally separates transient scratch data, single-session workflow payloads, cross-session user preferences, and global policy invariants using ADK's four native state scopes:

| Scope | Key Examples | Lifecycle | Purpose |
| :--- | :--- | :--- | :--- |
| **`app:`** | `app:max_daily_co2_kg`, `app:booking_approval_threshold_usd`, `app:catalog_version` | Shared across all users | Policy constants injected deterministically by `initialize_session_state`. |
| **`user:`** | `user:traveler_profile` | Cross-session per user | Persists home city, budget tier, preferred transit modes, dietary/accessibility needs, and daily CO2 goal. |
| **Session (default)** | `trip_brief`, `transit_research`, `stay_research`, `activity_research`, `draft_itinerary`, `audit_result`, `audit_iterations`, `latest_carbon_report`, `final_artifact_name` | Single conversation thread | Explicit typed data-flow contracts between Sequential, Parallel, and Loop stages. |
| **`temp:`** | `temp:invocation_started_epoch`, `temp:guardrail_blocked`, `temp:last_transit_search` | Single invocation only | Ephemeral telemetry and guardrail flags (never leaked into durable state). |

### Context Engineering Controls
- **Isolated Specialist Context (`include_contents="none"`):** `transit_researcher`, `stay_researcher`, `experience_researcher`, `itinerary_architect`, `sustainability_auditor`, and `report_publisher` receive only their scoped `{state_key}` inputs instead of the full conversation history.
- **Sliding-Window Event Compaction:** `EventsCompactionConfig` summarizes older turns every 12 events with a 2-event overlap via `LlmEventSummarizer`.
- **Context Caching:** `ContextCacheConfig` caches repeated prompt prefixes (`min_tokens=2048`, `ttl_seconds=1800`).
- **Artifact Offloading:** Full Markdown trip itineraries are stored via `ArtifactService` (`InMemoryArtifactService` locally, `GcsArtifactService` in Cloud Run) rather than bloated inline chat blobs.
- **Memory-Poisoning Protection:** `persist_session_to_memory` explicitly checks `state["temp:guardrail_blocked"]` before calling `add_session_to_memory()`, preventing blocked prompt-injection attempts from entering long-term memory.

---

## 3. Tool & Interface Boundaries

1. **Deterministic Local SQLite Repository (`app/data/catalog.py`)**: Gives tools real query, filter, join, and booking persistence semantics without hardcoded mock strings or paid external travel API keys.
2. **Local Python MCP Server (`mcp_server/carbon_registry_server.py`)**: Decouples third-party-style sustainability verification (`verify_eco_certification`, `get_carbon_offset_projects`, `get_city_sustainability_index`) behind the Model Context Protocol. Sub-agents receive scoped `tool_filter` subsets (least privilege) with a `registry_` prefix.
3. **Human-in-the-Loop Confirmation Gate**: `book_itinerary_tool = FunctionTool(book_itinerary, require_confirmation=needs_booking_approval)` pairs with `ResumabilityConfig(is_resumable=True)` to pause execution whenever a booking meets/exceeds the configured USD threshold (\$500 default) or exceeds 80 kg CO2e.
4. **A2A & REST/SSE Surface**:
   - `app/fast_api_app.py`: Wraps `get_fast_api_app(...)` and adds `/healthz`, `/readyz`, `/feedback`, and `/.well-known/agent.json`.
   - `app/a2a_app.py`: Exposes native A2A interoperability via `google.adk.a2a.utils.agent_to_a2a.to_a2a(root_agent)`.

---

## 4. Security & Privacy Threat Model

| Risk | Mitigation |
| :--- | :--- |
| Prompt injection / policy override | `SafetyGuardrailPlugin.before_model_callback` screens user inputs across all agents before model dispatch and sets `temp:guardrail_blocked=True`. |
| PII / API key leakage in responses or logs | `redact_sensitive_text()` scrubs emails, phone numbers, and API-key patterns in both `after_model_callback` and `StructuredJsonFormatter`. |
| Trace span prompt leakage | `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT` and `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false` are enforced by default in code and Terraform. |
| Unbounded tool spend / crashes | `before_tool_callback` enforces a synthetic budget ceiling (`$50,000`); `on_tool_error_callback` + `ReflectAndRetryToolPlugin` return structured recovery payloads. |
| Static cloud credentials in CI/CD | Zero JSON keys — `.github/workflows/deploy.yml` and `deployment/terraform/cicd/wif.tf` authenticate strictly via GitHub OIDC Workload Identity Federation scoped to a single repository. |
| Privileged container runtime | Multi-stage `Dockerfile` runs as non-root UID `10001` (`appuser`) with minimal runtime layers. |
