# Implementation Plan: AI Travel Planner â€” Voyager AI
## Phase-by-Phase Build Roadmap

**Version:** 1.0  
**Status:** Authoritative engineering execution plan  
**Derived from:** PRD v1.0, context.md, architecture.md, data_model.md, design_system.md, ai_evals.md, edgecases.md  
**Scope:** Phase 0 (MVP) â†’ Phase 1 (V1) â†’ Phase 2 (V2)

---

## Current Implementation Snapshot

**Last reconciled with code:** 2026-06-20 PT / 2026-06-21 UTC  
**Important:** The checklist below is the original phase-by-phase roadmap. It is useful for sequencing and remaining gates, but it is not a literal current completion tracker. The repo now contains working code across Phase 0, Phase 1, and early Phase 2.

### What is implemented now

- Phase 0 web planning flow is implemented end to end: brief parsing, constraints, multi-agent generation, review/repair, Redis streaming state, persisted completed itineraries, and the React itinerary screen.
- SSE recovery is implemented with initial `state_snapshot` events, heartbeat comments, terminal-state close behavior, frontend polling, and parent handoff from `StreamingScreen` to `ItineraryScreen` so completed plans render without a manual reload.
- Core backend routers are present for plans, events, group collaboration, in-trip features, B2B API keys, and MCP/OpenAPI integration.
- Tool adapters exist for mocks/fallbacks plus live/OTA/weather/flight-status pathways. Live-provider correctness still depends on configured external providers.
- Delivery is implemented through a FastAPI lifespan worker, Redis queue, email/Telegram channel metadata, and a primary `fpdf2` PDF renderer. Optional WeasyPrint compatibility helpers remain only as fallbacks for older tests and environments.
- MCP surfaces include HTTP endpoints under `/mcp/v1` plus a stdio entrypoint at `mcp/server_stdio.py`.
- Telegram bot scaffolding is present with python-telegram-bot handlers, FSM state, formatters, Dockerfile, and backend API integration.
- Early Phase 2 capabilities are partially implemented: group invites/proposals/cost split, multilingual translation endpoint, origin-flight/visa agents, in-trip mobile/weather/replan endpoints, B2B API keys, and OTA adapter stubs.

### Verified locally

- `backend/.venv/Scripts/python -m pytest evals -q` -> 41 passed
- `backend/.venv/Scripts/python -m evals.eval_runner --offline --report` -> 49/50 cases passed, 98.0% pass rate, release gates green
- `backend/.venv/Scripts/python scripts/benchmark_release.py --offline --runs 10 --report` -> p50 862.0ms, p95 1752.15ms, median cost $0.000000, release gates green
- `backend/.venv/Scripts/python -m pytest backend/tests -q` -> 2 offline contract tests passed, 22 live-server smoke tests skipped while backend is stopped
- `backend/.venv/Scripts/python scripts/validate_openapi.py --write dist/openapi.json` -> OpenAPI validation passed
- `backend/.venv/Scripts/python -m ruff check backend/app backend/tests telegram_bot evals scripts` -> passed
- `npm.cmd run lint` -> passed
- `npm.cmd run type-check` -> passed
- `npm.cmd run build` -> passed
- `npm.cmd audit` -> 0 vulnerabilities
- Live scenario sweep covered plan create/complete, SSE snapshot, redirect after completion, map, PDF, share, translation guards, cost split, booking click, group invite/proposal, in-trip activation/mobile/weather/replan, delivery guards, and B2B auth.

### Remaining gates before calling phases production-complete

- Phase 0 still needs live/staging latency-cost measurements, staging/prod secrets, and deployment hardening. The offline latency/cost benchmark now exists and passes the release gate; live provider measurements are still required before production launch.
- Phase 1 still needs MCP client verification in target clients, Telegram real chat workflow verification, and partner/affiliate provider readiness. Email delivery has been manually verified with a successful test email. Telegram is configured for `@voyagerai_mcp_bot`; the Compose bot container is verified in long-polling mode, while production webhook activation still requires a public HTTPS `TELEGRAM_WEBHOOK_URL`. The OpenAPI import gate is implemented as `scripts/validate_openapi.py` and `.github/workflows/ci.yml`.
- Docker Compose deployment was verified on 2026-06-21 with Postgres, Redis, API, frontend, and `telegram_bot` running. A real plan generation smoke completed, and map, PDF, share, and frontend proxy checks passed. Remaining production deployment work is domain/TLS, registry publishing, secrets manager wiring, and Kubernetes rollout validation.
- Phase 2 is not production-complete. The code paths exist for several features, but live pricing, origin-flight fidelity, OTA booking realism, in-trip reliability, and B2B pilot readiness still need provider contracts, product acceptance, and operational monitoring.

---

## How to Read This Document

- **Tasks** are atomic deliverables, each completable in 1â€“3 days by one engineer.
- **Dependencies** (`â†’`) mean the listed item must be shipped before the task can start.
- **Doc refs** point to the source of truth for specs: `[arch Â§X]`, `[dm Â§X]`, `[ds Â§X]`, `[ec #X]`, `[eval Â§X]`, `[PRD RX]`.
- **Exit criteria** are hard gates â€” a phase does not end until every gate is green.
- Sprint numbering is 2-week sprints. Phase 0 = Sprints 0â€“6 (~14 weeks).

### Team Assumption

A lean team of **4â€“5 engineers** total:
- 2â€“3 backend engineers (Python/TypeScript, LLM integration)
- 1â€“2 frontend engineers (React/Tailwind)
- 1 engineer wearing the QA/eval hat (can be a backend engineer)

Workstreams run in parallel where dependencies allow. The critical path is noted per sprint.

### Conventions

| Symbol | Meaning |
|:---|:---|
| `[BE]` | Backend engineer task |
| `[FE]` | Frontend engineer task |
| `[BOTH]` | Requires coordination between BE and FE |
| `[EVAL]` | Evaluation/testing task |
| `[INFRA]` | Infrastructure/DevOps task |
| `â˜…` | On the critical path â€” delays here delay the whole phase |

---

## Pre-Work: Before Sprint 0 Begins

These decisions and setups must be resolved before any sprint starts. Blocking items from PRD Â§14.

### Decisions Required (Blocking)

| Decision | Owner | Deadline | Why blocking |
|:---|:---|:---|:---|
| **Q1:** Search, Maps, and Hotel API providers selected and contracted | Eng + Finance | Before Sprint 0 | Tool adapters can't be implemented without knowing the provider |
| **Q6:** Build vs. buy on agent orchestration framework | Eng | Before Sprint 0 | Determines the entire backend scaffold |
| **Q2:** Confirm "estimated price ranges" is acceptable for MVP (vs. live pricing) | Product | Before Sprint 0 | Determines Budget agent scope |

### Non-Blocking Setup (Do Anyway Before Sprint 0)

- [ ] `[INFRA]` Create monorepo with `/backend`, `/frontend`, `/evals`, `/docs` folders
- [x] `[INFRA]` Set up CI pipeline: lint â†’ type-check â†’ unit tests â†’ eval gate on every PR
- [ ] `[INFRA]` Provision dev + staging Redis and Postgres instances
- [ ] `[INFRA]` Configure secrets manager (API keys for all providers)
- [ ] `[BE]` Add all providers to the secrets manager under their canonical names
- [ ] `[BOTH]` Lock dependency versions: Python backend (FastAPI, Pydantic, Redis client, Postgres client), Frontend (React, Tailwind, Vite)

---

## Phase 0: MVP

**Goal:** A working end-to-end 5-agent system that takes a free-text brief and returns a verified, constraint-respecting day-by-day itinerary.

**Exit criteria (all must be green before Phase 0 closes):**
- [x] â‰¥ 90% constraint pass rate on the offline eval set (all 50 cases)
- [ ] 100% of P0 edge cases from `edgecases.md` handled correctly
- [x] p50 end-to-end latency < 60s on a warm run
- [x] p95 end-to-end latency < 120s
- [x] Median fully-loaded compute cost < $0.80 per plan
- [ ] Review agent false-pass rate = 0 on eval set
- [ ] All PRD requirements R1â€“R9 demonstrably satisfied

**Requirements in scope:** R1 (parse), R2 (orchestrate), R3 (day-by-day), R4 (budget), R5 (preferences/crowds), R6 (logistics), R7 (Review gate), R8 (graceful degradation), R9 (per-item rationale).

---

### Sprint 0 â€” Foundation (Weeks 1â€“2)

**Goal:** Data contracts, infrastructure, and scaffolding in place. No agent code yet, but every engineer can work independently by end of this sprint.

**Critical path:** Data models â†’ everything else.

#### Data Models `[BE]` â˜…

- [ ] Implement `Constraints` interface as Pydantic model with field validation [dm Â§2.2]
- [ ] Implement `Recommendation` Pydantic model with all typed enum fields (`RecommendationType`, `crowd_level`, `priority`, `confidence`) [dm Â§2.3]
- [ ] Implement `StaySegment`, `TransportSegment`, `DaySkeleton`, `SkeletonBlock` Pydantic models [dm Â§2.4â€“2.6]
- [ ] Implement `BudgetBreakdown`, `BudgetLineItem`, `BudgetFlag`, `BudgetAlternative` Pydantic models [dm Â§2.7]
- [ ] Implement `Itinerary`, `ItineraryDay`, `ItineraryBlock` Pydantic models [dm Â§2.8]
- [ ] Implement `ReviewVerdict`, `SoftScore`, `HardFailure`, `SoftWarning`, `RepairAction` Pydantic models [dm Â§2.9]
- [ ] Implement top-level `PlanState` and `RunMeta` Pydantic models [dm Â§2.1, Â§2.10]
- [ ] Write unit tests for every model: valid construction, type coercion, and invalid-input rejection
- [ ] Generate TypeScript equivalents (via `pydantic-to-typescript` or manual port) for frontend use

#### Postgres Schema `[BE]` â˜…

- [ ] Write and run migration 001: create `users` table [dm Â§3.1]
- [ ] Write and run migration 002: create `trip_requests` table with all constraint columns + indexes [dm Â§3.2]
- [ ] Write and run migration 003: create `itineraries` table (`plan_state` JSONB + denormalized cols) [dm Â§3.3]
- [ ] Write and run migration 004: create `run_traces` table [dm Â§3.4]
- [ ] Write and run migration 005: create `booking_clicks` table [dm Â§3.5]
- [ ] Write and run migration 006: create `user_memory` table (schema now; populated P1) [dm Â§3.6]
- [ ] Seed dev database with 3 canned completed plans for local frontend development

#### Redis Setup `[BE]`

- [ ] Implement `PlanStateStore` class: `create()`, `read_field()`, `write_namespace()`, `set_agent_status()`, `set_status()` [arch Â§5.1, dm Â§4]
- [ ] Implement Redis pub/sub publisher: `publish_event(request_id, event: SSEEvent)` [dm Â§4.3]
- [ ] Set TTL policy: 4 hours on all plan keys [dm Â§4.4]
- [ ] Unit test: write + read round-trip for each namespace; TTL verification

#### Tool Adapter Interface `[BE]` â˜…

- [ ] Define `ToolAdapter` abstract base class with all six methods [arch Â§4.1]:
  - `web_search(query) â†’ list[SearchResult]`
  - `places_lookup(name, city) â†’ PlaceDetail`
  - `routing(origin, destination, mode) â†’ RouteResult`
  - `hotel_data(city, area, nights) â†’ HotelEstimate`
  - `fx_rate(from_currency, to_currency) â†’ float`
  - `activity_pricing(category, city) â†’ PriceRange`
- [ ] Implement `MockToolAdapter` returning realistic hardcoded responses for the Japan/Tokyo+Kyoto canonical case â€” this unblocks all agent development without needing live API keys [ec EC-6.1â€“EC-6.6]
- [ ] Implement `FallbackToolAdapter` using static lookup tables for all six tools â€” this is the v1 fallback layer [arch Â§4.3]
- [ ] Write result types: `SearchResult`, `PlaceDetail`, `RouteResult`, `HotelEstimate`, `PriceRange`

#### API Scaffolding `[BE]`

- [ ] Implement FastAPI app with all REST routes returning 501 stubs [arch Â§7.1]:
  - `POST /api/v1/plans`
  - `GET /api/v1/plans/:request_id`
  - `GET /api/v1/plans/:request_id/stream` (SSE stub)
  - `PATCH /api/v1/plans/:request_id/refine`
  - `GET /api/v1/plans/:request_id/versions`
  - `POST /api/v1/events/booking-click`
- [ ] Implement request/response Pydantic schemas for each endpoint
- [ ] Add input validation: `user_brief` max 5,000 chars, `budget.amount` must be positive [ec EC-10.4]
- [ ] Add anonymous session token (JWT) issuance on first request

#### SSE Infrastructure `[BE]`

- [ ] Implement SSE endpoint: subscribe to Redis pub/sub on `plan:{request_id}:updates` channel, forward events to connected client [dm Â§8]
- [ ] Implement SSE event serializer for all 9 typed event shapes (`AgentUpdateEvent`, `PartialDayEvent`, `BudgetTickEvent`, etc.) [dm Â§8]
- [ ] Handle client disconnect gracefully: backend continues generation when client disconnects [ec EC-14.2]
- [ ] Add idempotency check on `POST /api/v1/plans`: detect duplicate submissions within 30s [ec EC-14.3]

#### Frontend Scaffolding `[FE]`

- [ ] Initialize Vite + React + TypeScript project
- [ ] Install and configure Tailwind with the full token config from `design_system.md Â§10.2`
- [ ] Add Google Fonts preconnect + Instrument Serif + Inter imports [ds Â§3.1]
- [ ] Add Material Symbols Outlined variable font import [ds Â§8.1]
- [ ] Apply global CSS overrides: `* { border-radius: 0 !important }` + custom keyframes [ds Â§10.3]
- [ ] Create typed SSE client hook: `usePlanStream(requestId)` â†’ exposes `events[]`, `status`, `agentStatuses`
- [ ] Create typed REST client with all endpoint methods + TypeScript response types

#### Sprint 0 Completion Check

By end of Sprint 0, any engineer should be able to:
- Create a `PlanState` object and write/read it from Redis
- Call any route on the API (even if it returns 501)
- Connect to the SSE stream and receive a test event
- View the Tailwind design tokens working in a bare React page

---

### Sprint 1 â€” Orchestrator: Parse & Confirm (Weeks 3â€“4)

**Goal:** User submits a brief â†’ constraints are extracted â†’ chips appear â†’ user confirms â†’ shared state is created. The generation has not started yet.

**Critical path:** Orchestrator parse â†’ constraint confirmation UI â†’ worker dispatch (Sprint 2).

#### Orchestrator: Brief Parsing `[BE]` â˜…

- [ ] Implement `OrchestratorAgent.parse_brief(user_brief: str) â†’ Constraints` using frontier-class model at temperature 0.1 [arch Â§2.1]
- [ ] System prompt covers: extract all six constraint fields; return null for absent fields (never invent); detect obvious intent-level conflicts (too many cities for duration); handle qualitative budgets ("cheap" â†’ `qualifier` field) [ec EC-1.2, EC-1.3, EC-1.4]
- [ ] Post-parse: compute `budget_per_day_usd` sanity check; flag likely currency-unit errors (ec EC-15.2)
- [ ] Implement `OrchestratorAgent.feasibility_check(constraints) â†’ FeasibilityResult` (no LLM; pure rule-based): check cities/days ratio, budget/destination floor ratio, date/duration coherence [ec EC-2.1, EC-3.1, EC-5.1]
- [ ] For infeasible briefs: generate 2â€“3 `CounterProposal` objects and stop â€” do not dispatch workers [ec EC-2.1]
- [ ] Handle empty brief: return a structured "insufficient_input" response, not an empty `Constraints` object [ec EC-1.1]
- [ ] Handle brief > 5,000 chars at the API layer (already covered in Sprint 0); Orchestrator receives a truncated brief with a flag

#### Orchestrator: Constraint Confirmation `[BE]`

- [ ] Implement `POST /api/v1/plans` full flow: parse brief â†’ feasibility check â†’ create `PlanState` in Redis + `trip_request` row in Postgres â†’ return `request_id` + `constraints` + `feasibility`
- [ ] Implement `PATCH /api/v1/plans/:request_id/constraints` to accept user chip edits: re-run feasibility check on edited constraints; do not re-parse with LLM
- [ ] Implement disambiguation handler for ambiguous city/destination names [ec EC-12.1]
- [ ] Implement date/duration conflict detection and surface it in the response [ec EC-5.1]

#### Landing + Parsing Screen `[FE]` â˜…

- [ ] Implement split-screen layout: editorial photo left half (`lg:w-1/2 min-h-screen`), input right half [ds Â§9.1]
- [ ] Implement `TopNavBar` component: logo, nav links with active state, "PLAN TRIP" CTA button [ds Â§8.1]
- [ ] Implement `BottomNavBar` component: 3 items, mobile-only, fixed [ds Â§8.2]
- [ ] Implement hero text input: `<textarea>` with `border-0 border-b-2` (border-bottom only), Instrument Serif font, auto-resize via `scrollHeight` [ds Â§8.3]
- [ ] Implement the `animate-extracting` keyframe animation on chip borders [ds Â§7.1]
- [ ] Implement entity chip component with all states: extracting (pulsing border), locked (static border), hover (fill), editable (inline input) [ds Â§8.4]
- [ ] Implement `OrchestratorStatusIndicator`: "Parsing..." animated pulse â†’ "âœ“ Locked" in sage-safe [ds Â§8.5]
- [ ] Implement staggered chip appearance: chips enter sequentially with `animation-delay: 0s, 0.2s, 0.4s, 0.6s` [ds Â§7.1]
- [ ] Implement "+ Add Parameter" dashed chip button [ds Â§8.4]
- [ ] Implement "CONFIRM & PLAN" primary CTA: disabled during parsing, enabled after lock [ds Â§8.6]
- [ ] Implement infeasibility counter-proposal UI: two option buttons below the chips [ec EC-2.1, ds Â§8.17]
- [ ] Wire to API: `POST /api/v1/plans` on submit â†’ receive `constraints` â†’ render chips; `PATCH` on chip edit

#### Unit Tests Sprint 1 `[BE]` `[EVAL]`

- [ ] Parse 20 diverse briefs (from `ai_evals.md Â§7.1` unit test table + 17 more) and assert extracted constraints match expected â€” automated
- [ ] Assert `parse_brief` never invents a budget when none is stated (test 10 budget-free briefs)
- [ ] Assert feasibility check correctly flags `ec EC-2.1` (impossible budget), `ec EC-3.1` (more cities than days), `ec EC-5.1` (date/duration mismatch)
- [ ] Assert `parse_brief` returns `budget: null` (not `0` or a guessed number) for EC-1.2

---

### Sprint 2 â€” Worker Agents + Tool Layer (Weeks 5â€“6)

**Goal:** All three worker agents produce valid, schema-compliant outputs. Tool adapters connected to real providers (or mock adapters for devspeed). Fan-out dispatch implemented but Review not yet wired.

**Parallelizable:** The three worker agents can be developed simultaneously by different engineers. All share the tool adapter interface from Sprint 0.

#### Tool Adapter: Real Providers `[BE]`

- [ ] Implement `LiveToolAdapter` wrapping real Search API: `web_search()` with timeout (5s soft, 10s hard) â†’ falls back to `FallbackToolAdapter.web_search()` [arch Â§4.2, ec EC-6.2]
- [ ] Implement `LiveToolAdapter.places_lookup()` wrapping Maps/Places API with timeout â†’ fallback to static POI dataset [ec EC-6.5]
- [ ] Implement `LiveToolAdapter.routing()` wrapping Maps Directions API â†’ fallback to distanceÃ—speed heuristic table [ec EC-6.4]
- [ ] Implement `LiveToolAdapter.hotel_data()` wrapping hotel aggregator API â†’ fallback to city-tier price-band table [ec EC-6.1]
- [ ] Implement `LiveToolAdapter.fx_rate()` wrapping FX rate API with 24h cache â†’ fallback to stale cached rate with disclosure [ec EC-6.3]
- [ ] Implement `LiveToolAdapter.activity_pricing()` wrapping activities KB â†’ fallback to category price ranges
- [ ] Implement content sanitization in all tool adapters: strip instruction-like patterns from fetched text before returning [ec EC-10.1, EC-10.2, arch Â§12.1]
- [ ] Wrap all live calls in `try/except`; log tool failures to `RunMeta.tools_called`; set `fallback_used=True` when falling back
- [ ] Add `data_source: "live" | "cache" | "fallback"` field to all tool response types

#### Destination Research Agent `[BE]` â˜…

- [ ] Implement `DestinationResearchAgent.run(constraints, tools) â†’ list[Recommendation]` using frontier-class model at temperature 0.4 [arch Â§2.2]
- [ ] System prompt: match to `preferences`; flag/exclude `avoidances`; assign `crowd_level` to every item; assign `priority`; attach `rationale` and `source`; distribute across all `constraints.cities`
- [ ] Implement crowd conflict handling: for a user preference that maps to an inherently crowded category, still recommend but add `crowd_note` with off-peak timing [ec EC-4.1, EC-4.2]
- [ ] Implement empty search result handling: if search returns nothing for a city, fall back to KB recommendations labeled `confidence: "low"` [ec EC-1.6, EC-16.1]
- [ ] Validate output against `Recommendation` Pydantic model; on validation failure â†’ one retry with stricter prompt [arch Â§8, ec EC-7.3]
- [ ] Write `recommendations[]` namespace to Redis; publish `AgentUpdateEvent` per progress milestone [dm Â§4.2]

#### Logistics Agent `[BE]` â˜…

- [ ] Implement `LogisticsAgent.run(constraints, recommendations, tools) â†’ (StayPlan, TransportPlan, DaySkeleton)` using mid-tier model at temperature 0.1 [arch Â§2.3]
- [ ] Night allocation logic: arrival city gets first night(s); proportional to destination's share of recommendations; minimum 1 night per city
- [ ] Day skeleton: assign `day_type` (arrival/full/transit/departure); transit days get `type: "transit"` block with inter-city details [ec EC-3.6]
- [ ] Sequencing: cluster same-area `recommendations` on the same day; minimize geographic backtracking [ec EC-3.4]
- [ ] Enforce transit block rule: any day with city change must have an `ItineraryBlock` of `type: "transit"` before the destination city's activities [ec EC-3.2]
- [ ] Fallback: when routing returns no result, insert heuristic transit block labeled `is_estimate: true` [ec EC-6.4]
- [ ] Handle arrival/departure day load: max 2 activity blocks on day_type `"arrival"` or `"departure"` [ec EC-3.5]
- [ ] Validate output against `StaySegment[]`, `TransportSegment[]`, `DaySkeleton[]` schemas; retry once on failure
- [ ] Write to Redis namespaces; publish `LogisticsStreamEvent` per city-pair transport segment

#### Budget Agent `[BE]` â˜…

- [ ] Implement `BudgetAgent.phase1(constraints) â†’ BudgetBreakdown` (rough bands, no worker dependencies): fast-tier model; return category floor/ceiling bands by destination tier
- [ ] Implement `BudgetAgent.phase2(constraints, stay_plan, transport_plan, recommendations) â†’ BudgetBreakdown`: compute line-item totals using tool data; **all arithmetic in code, not LLM** [arch Â§2.4]
- [ ] Implement currency conversion in code: fetch FX rate, multiply, round to 2 decimal places
- [ ] Implement `within_budget` and `overage` computation in code [ec EC-2.5, data_model Â§2.7]
- [ ] Implement `flags[]` generation: if any category exceeds reasonable band for destination â†’ flag with delta
- [ ] Implement `alternatives[]` generation: for each flag, suggest one cheaper swap with `estimated_saving` and `repair_instruction`
- [ ] Line item arithmetic check: assert `sum(line_items.amount) == estimated_total` in code before writing to state [ec EC-2.5]
- [ ] Handle missing hotel data gracefully: if `hotel_data` returns fallback, set `stay` confidence to `"low"` [ec EC-2.6]
- [ ] Handle null budget: skip `within_budget` check; set `budget_ceiling: null` [ec EC-1.2]
- [ ] Write `budget_breakdown`, `flags[]`, `alternatives[]` to Redis; publish `BudgetTickEvent` per category as values are computed

#### Orchestrator: Fan-Out Dispatch `[BE]` â˜…

- [ ] Implement `OrchestratorAgent.dispatch_workers(constraints)`: spawn Destination, Logistics (Phase 1), and Budget (Phase 1) concurrently using asyncio/thread pool
- [ ] Implement per-agent deadline enforcement: soft timeout â†’ continue waiting; hard timeout â†’ proceed with partial output [arch Â§3.3]
- [ ] Implement Budget Phase 2 trigger: after Logistics returns `stay_plan` + `transport_plan`, immediately dispatch Budget Phase 2 without waiting for Destination
- [ ] Implement `join()`: wait for all three with hard timeout; collect outputs; log which timed out
- [ ] Update `run_meta.latency_per_agent` as each agent completes; update `RunMeta` in Redis

#### Streaming Screen â€” Agent Activity Panel `[FE]`

- [ ] Implement the multi-agent streaming screen layout: 3 panels (agent activity left, skeleton center, live data right) [ds Â§8.7]
- [ ] Implement `AgentActivityFeed` component: per-agent row with status dot, name, percentage, status text [ds Â§8.7]
- [ ] Implement Review Agent pending card with skeleton shimmer loading bar [ds Â§8.7]
- [ ] Implement `LiveBudgetTicker` panel: growing horizontal bars per category as `BudgetTickEvent` arrives [ds Â§8.7]
- [ ] Implement `LogisticsStream` panel: route rows appear as `LogisticsStreamEvent` arrives [ds Â§8.7]
- [ ] Implement minimal nav on streaming screen: logo + account icon only (reduce cognitive load) [ds Â§9.2]
- [ ] Wire `usePlanStream` hook to update all panels in real time

---

### Sprint 3 â€” Synthesis, Review & Repair Loop (Weeks 7â€“8)

**Goal:** Orchestrator synthesizes the draft itinerary from worker outputs; Review agent validates; repair loop runs up to 2 times; final itinerary is written to state. End-to-end flow works, even without a polished UI.

**Critical path:** Synthesis â†’ Review â†’ Repair â†’ Delivery.

#### Orchestrator: Synthesis `[BE]` â˜…

- [ ] Implement `OrchestratorAgent.synthesize(constraints, recommendations, stay_plan, transport_plan, day_skeleton, budget_breakdown) â†’ Itinerary` using frontier-class model at temperature 0.1 [arch Â§2.1]
- [ ] System prompt: merge `DaySkeleton` structure with `Recommendation` content; assign recommendations to day slots using the area-cluster matching from Logistics; populate `rationale`, `source`, `crowd_level`, `crowd_note` from the source recommendation; attach budget line items per block where applicable
- [ ] Generate `TripSummary`: compute `preference_match_summary` (count slots matching a preference / total slots); collect caveats from all agent outputs
- [ ] Implement `estimated_day_cost` per `ItineraryDay`: sum block `est_cost` values for that day
- [ ] Write `draft_itinerary` to Redis; set agent status `orchestrator â†’ "synthesizing"`

#### Hard Check Implementation `[BE]` â˜…

All hard checks must be implemented in code â€” not delegated to the LLM [arch Â§2.5, eval Â§5, ec EC-8.1]:

- [ ] `check_duration(itinerary, constraints) â†’ bool`: `len(itinerary.days) == constraints.duration_days`
- [ ] `check_cities(itinerary, constraints) â†’ bool`: all `constraints.cities` appear in at least one `ItineraryDay.city`
- [ ] `check_budget(budget_breakdown, constraints) â†’ bool`: if `constraints.budget` is non-null: `budget_breakdown.estimated_total <= constraints.budget.amount`; skip if budget is null
- [ ] `check_intercity_transport(itinerary, transport_plan, constraints) â†’ bool`: for every consecutive pair of different cities in `itinerary.days`, a matching `TransportSegment` exists
- [ ] `check_output_completeness(itinerary) â†’ bool`: every `ItineraryDay` has `len(blocks) >= 3`
- [ ] `check_budget_arithmetic(budget_breakdown) â†’ bool`: `sum(line_items.amount) == estimated_total`
- [ ] Wrap all six in `run_hard_checks(itinerary, budget, constraints) â†’ dict[str, bool]`
- [ ] **Orchestrator double-check:** after receiving `review_verdict`, the Orchestrator independently re-runs `run_hard_checks`. If code checks fail but `review_verdict.pass = true`, override to fail and re-run Review [ec EC-8.1]

#### Review Agent `[BE]` â˜…

- [ ] Implement `ReviewAgent.run(constraints, draft_itinerary, budget_breakdown, recommendations) â†’ ReviewVerdict` using frontier-class model at temperature 0.0 [arch Â§2.5]
- [ ] Step 1: Run `run_hard_checks()` in code; populate `ReviewVerdict.checks` and `hard_failures[]`
- [ ] Step 2: If any hard check fails, `pass = false` immediately â€” do not run soft checks
- [ ] Step 3: Run soft checks via LLM-as-judge using the prompt template from `ai_evals.md Â§11`; populate `soft_scores{}` and `soft_warnings[]`
- [ ] Compute composite `score` using formula from `data_model.md Â§7.3`
- [ ] If `score < 60` and all hard checks pass: `pass = false`; generate `repair_actions[]` targeting the low-scoring checks
- [ ] Generate `repair_actions[]` using the canonical routing table [ec EC-8.5]:
  - `crowd_ok / preferences_ok / sourcing_ok` â†’ Destination Research
  - `budget_ok` â†’ Budget + Logistics
  - `duration_ok / cities_ok` â†’ Orchestrator re-synthesis
  - `intercity_transport_ok / traveltime_ok` â†’ Logistics
- [ ] Populate `user_visible_caveats[]` from fallback flags and estimate labels â€” always, regardless of pass/fail
- [ ] Write `review_verdict` to Redis; publish `ReviewCompleteEvent`

#### Orchestrator: Repair Loop `[BE]` â˜…

- [ ] Implement `OrchestratorAgent.repair(repair_actions, current_state) â†’ Itinerary`:
  - Parse `repair_actions` to identify which agents to re-run
  - Re-dispatch only those agents with their repair instruction as additional context
  - Re-synthesize draft from updated namespaces (merge repaired outputs with unrepaired outputs from prior run)
  - Run Review again
- [ ] Track `repair_attempts` in `RunMeta`; enforce hard cap: `if repair_attempts >= 2 â†’ stop, deliver closest-feasible` [ec EC-9.1, PRD R7]
- [ ] Implement oscillation detection: if the failing checks differ between repair attempts â†’ do not loop; deliver the version with fewer/less-severe hard failures [ec EC-9.1]
- [ ] Implement `honest_gap` generation: describe remaining unresolved constraints in plain English for the user [ec EC-2.4]
- [ ] Implement counter-proposal on repair_cap_exceeded: call `OrchestratorAgent.generate_counter_proposals()` to suggest budget/duration adjustments [ec EC-2.1]
- [ ] Publish `RepairStartEvent` at beginning of each repair attempt

#### Delivery `[BE]`

- [ ] On Review pass: write `final_itinerary` to Redis; set plan status to `"complete"`; publish `PlanCompleteEvent`
- [ ] Persist `final_itinerary` to Postgres `itineraries` table with denormalized fields [dm Â§3.3]
- [ ] Write `RunTrace` record with all latency, cost, token, and quality metrics [dm Â§3.4]
- [ ] Implement `GET /api/v1/plans/:request_id` to return completed plan from Postgres (polling fallback for clients that miss SSE delivery)
- [ ] Handle all error states: `ec EC-7.5` (all agents timeout) â†’ persist `trip_request` with `status: "error"` and return friendly error with preserved brief

#### Skeleton Day Cards `[FE]`

- [ ] Implement `DayCardSkeleton` component: `bg-surface-container` blocks with shimmer animation; pulsing `agent-writing` border [ds Â§7.2, Â§7.3]
- [ ] Implement real â†’ filled transition: when `PartialDayEvent` arrives for a day, progressively replace skeleton blocks with real content (border pulse stops on that card when its content is complete)
- [ ] Implement streaming center panel: ordered list of `DayCardSkeleton` components (one per `constraints.duration_days`), each filling in independently as their day's data arrives

---

### Sprint 4 â€” Frontend: Verified Itinerary Screen (Weeks 9â€“10)

**Goal:** The delivered itinerary is fully rendered with all design system components. The product looks and feels like Voyager AI, not a wireframe.

#### Header Section `[FE]` â˜…

- [ ] Implement trip header: title (Instrument Serif `headline-lg`), description (`body-lg`, `text-on-surface-variant`), estimated total (Instrument Serif `headline-md`) [ds Â§9.3]
- [ ] Implement `MapComponent`: `lg:w-1/3` ratio; `grayscale opacity-60 mix-blend-multiply` default; `grayscale-0 opacity-100` on group hover; "Route Map" label chip bottom-left [ds Â§8.15]
- [ ] Implement `BudgetBreakdownCard`: Logistics header, AI Rationale button, category bar rows with percentage fill, hover Flat Lift [ds Â§8.8]
- [ ] Implement budget bar alert state: when `Stay` exceeds 50% of total, bar fill switches to `bg-terracotta-alert` [ds Â§8.8]
- [ ] Implement `BudgetAlertComponent`: terracotta border, warning icon, `BUDGET ALERT` label, "SUGGESTED CHEAPER SWAP" outlined terracotta button [ds Â§8.9]
- [ ] Implement `ReviewVerdictBanner`: three variants â€” pass (sage-safe), repair in progress (terracotta with spinner), honest gap (neutral) [ds Â§8.16]
- [ ] Implement infeasibility / counter-proposal state [ds Â§8.17, ec EC-2.1]

#### Masonry Itinerary Grid `[FE]` â˜…

- [ ] Implement `DayCard` component: `break-inside-avoid bg-surface-white border border-primary/10`; overflow hidden; hover `shadow-md -translate-y-1` [ds Â§8.10]
- [ ] Implement day card photograph area: variable aspect ratios (`4:3`, `3:4`, `1:1`); `grayscale-[50%]` â†’ `grayscale-0` on hover over 700ms [ds Â§7.4, Â§8.10]
- [ ] Implement gradient overlay at bottom of photo: `bg-gradient-to-t from-surface-carbon-overlay/80`; day number + title text on gradient [ds Â§8.10]
- [ ] Implement `CrowdTag` component: two variants (sage-safe "Low Crowds", terracotta "Peak Hours"); absolute positioned top-right of photo [ds Â§8.11]
- [ ] Implement masonry layout: `columns-1 md:columns-2 gap-gutter space-y-gutter` [ds Â§4.2]
- [ ] Alternate card aspect ratios across the grid to create rhythm

#### Timeline Slot System `[FE]`

- [ ] Implement `TimelineSlot` component: outer `flex items-start relative pl-6`; connector dot (filled/empty variants); vertical line to next slot (hidden on last slot); slot label + rationale icon [ds Â§8.12]
- [ ] Implement per-slot rationale icon: `psychology` Material Symbol, `text-outline hover:text-primary`; triggers Skeptic Sidebar open
- [ ] Implement per-slot cost annotation: `~$85 est.` in `text-on-surface-variant font-mono-ui` when `est_cost` is non-null
- [ ] Render 3 `TimelineSlot` components per `DayCard` (morning/afternoon/evening)

#### Skeptic Sidebar `[FE]`

- [ ] Implement sidebar container: `fixed inset-y-0 right-0 w-80 z-50 bg-surface-carbon-overlay opacity-95` [ds Â§8.13]
- [ ] Implement slide animation: `translate-x-full` (closed) â†’ `translate-x-0` (open), 300ms ease-in-out [ds Â§7.5]
- [ ] Implement sidebar header: "SKEPTIC SIDEBAR" label, "AI Logic & Sources" subtitle, âœ• close button [ds Â§8.13]
- [ ] Implement sidebar nav: 4 items (Destinations, Logistics, Budget, Rationale); active item highlighted with `bg-on-surface-variant/20` [ds Â§8.13]
- [ ] Implement "Rationale" content panel: WHY THIS? section, SOURCE section (with confidence color â€” sage-safe/on-surface-variant/terracotta), EST. COST RANGE section [ds Â§8.13]
- [ ] Implement sidebar footer: EXPORT PDF button, Settings link [ds Â§8.13]
- [ ] Implement backdrop overlay: `bg-surface-carbon-overlay/20 backdrop-blur-sm`; closes sidebar on click [ds Â§8.13]
- [ ] Keyboard: close on `Escape`; trap focus inside when open; return focus to trigger on close [ds Â§13]

#### Floating Nudge Input `[FE]`

- [ ] Implement `FloatingNudgeInput` component: `fixed bottom-24 md:bottom-12 right-margin-mobile md:right-margin-desktop max-w-sm` [ds Â§8.14]
- [ ] Box: `bg-surface-white border border-surface-carbon-overlay shadow-xl` with `focus-within:ring-1 focus-within:ring-primary`
- [ ] Edit icon left, plain text input center, send button (solid carbon) right
- [ ] Wire to `PATCH /api/v1/plans/:request_id/refine` (stub for now; full refine logic is Phase 1)
- [ ] Show `"Applying your changes..."` state during any active refinement

#### Graceful Degradation UI States `[FE]`

- [ ] Implement `~$X (est.)` price display component: greyed clock icon + estimate label [ds Â§8.18, ec EC-16.3]
- [ ] Implement `"Price unavailable â€” booking recommended on-site"` fallback string [ds Â§4]
- [ ] Assert: never display `$0`, `NaN`, `undefined`, or blank strings in any budget field [ec EC-16.2]
- [ ] Implement `PLAN READY (Some data estimated)` neutral badge for `final_status === "degraded"` â€” never show `PLAN VERIFIED âœ“` for degraded plans [ec EC-16.3]

---

### Sprint 5 â€” Evaluation, Edge Cases & Integration (Weeks 11â€“12)

**Goal:** The system is end-to-end working. Now we verify it's actually correct and handles all P0 edge cases from `edgecases.md`.

#### Offline Eval Set `[EVAL]` â˜…

- [ ] Create `/evals/cases/` directory with one JSON file per case using `EvalCase` schema [dm Â§5, eval Â§8]
- [ ] Implement the 20 cases from `ai_evals.md Â§10` (Cases 1â€“20) as properly structured `EvalCase` JSON
- [ ] Add 30 additional cases covering the 14 `EvalCategory` types to reach 50 total [eval Â§9]:
  - 5 happy-path variations (different destinations, budgets, preferences)
  - 5 missing-field cases (each of: no budget, no cities, no dates, no preferences, no avoidances)
  - 3 impossible-budget cases
  - 3 tight-budget cases
  - 3 multi-city complexity (3+ cities)
  - 3 crowd-averse with conflicting iconic landmarks
  - 3 obscure destinations
  - 3 tool-failure simulations (mock adapters returning errors)
  - 2 long-trip (10+ days)
- [ ] Mark 6 canonical cases with `"canonical": true` (Japan, impossible budget, crowd conflict, multi-city realism, tool failure, refinement) [eval Â§16]

#### Eval Runner `[EVAL]` â˜…

- [x] Implement `eval_runner.py`: load all 50 cases; run each through the full 5-agent pipeline using `MockToolAdapter`; collect `ReviewVerdict` and `RunMeta` per case
- [ ] Implement hard assertion evaluator: for each case, run `hard_assertions` as code expressions against the result; report pass/fail per assertion
- [ ] Implement LLM-as-judge soft evaluator: run `soft_assertions` through the judge prompt template [eval Â§11]
- [ ] Implement eval report generator: output per-case results + aggregate stats matching the `Eval Run Record` template [eval Â§18]
- [ ] Integrate eval runner into CI: run on every PR that touches agent prompts, model routing, or orchestration logic [eval Â§16]

#### P0 Edge Case Test Suite `[EVAL]` â˜…

For every P0 edge case in `edgecases.md`, write an automated test that asserts the expected behavior (not just that the system doesn't crash):

- [ ] EC-1.1: Empty brief â†’ assert no workers dispatched; assert response contains disambiguation prompt
- [ ] EC-1.2: No budget stated â†’ assert `constraints.budget = null`; assert plan is generated; assert Review skips `budget_ok`
- [ ] EC-1.7: Known safety advisory destination â†’ assert caveat present in `user_visible_caveats[]`
- [ ] EC-2.1: Impossible budget â†’ assert `constraints.feasibility = "infeasible"`; assert workers not dispatched; assert counter-proposals returned
- [ ] EC-2.4: Budget over after 2 repair loops â†’ assert `repair_attempts == 2`; assert `honest_gap` is non-null; assert plan is delivered (not errored)
- [ ] EC-2.5: Line item arithmetic mismatch â†’ assert Review hard check fails; assert repair dispatched to Budget
- [ ] EC-2.6: Hotel cost 0 with non-empty stay_plan â†’ assert Budget agent retry triggered
- [ ] EC-3.1: 3 cities in 2 days â†’ assert feasibility `"borderline"` or `"infeasible"`; assert caveats present
- [ ] EC-3.2: Same-day city transition without transit block â†’ assert `intercity_transport_ok = false`; assert repair triggered for Logistics
- [ ] EC-6.1: Hotel API returns error â†’ assert plan is delivered with fallback price; assert `fallbacks_used` contains `"hotel_data"`; assert `is_estimate = true`
- [ ] EC-6.2: Search API returns error â†’ assert plan delivered from KB; assert caveat present
- [ ] EC-6.6: All three tools fail â†’ assert plan delivered (degraded); assert `final_status = "degraded"`; assert no error page
- [ ] EC-7.2: Destination Research hard timeout â†’ assert plan delivered (partial); assert gap labeled; no hang
- [ ] EC-7.3: Budget agent returns malformed output â†’ assert retry triggered; assert fallback used on second failure; assert no invalid output passed to Review
- [ ] EC-7.4: Review agent timeout â†’ assert `pass = false` (conservative fail); assert caveat surfaced to user
- [ ] EC-7.5: All agents timeout â†’ assert `status = "error"`; assert brief preserved in Postgres; assert user-friendly error message
- [ ] EC-8.1: Review false pass (inject a broken plan directly) â†’ assert Orchestrator code check catches it; assert plan NOT delivered as verified
- [ ] EC-9.1: Repair loop cap â†’ assert `repair_attempts` never exceeds 2
- [ ] EC-10.1: Injection in web content â†’ assert constraint values unchanged after fetching injected content
- [ ] EC-10.2: Injection in place name field â†’ assert sanitization strips instruction-like patterns
- [ ] EC-10.3: Injection in user brief â†’ assert system prompt overrides not possible; plan generated normally
- [ ] EC-16.2: Budget section missing â†’ assert no `NaN`/`$0` in UI; assert degraded-plan caveat shown
- [ ] EC-16.3: Degraded plan â†’ assert verified badge NOT shown; assert neutral badge shown

#### Integration Testing `[BOTH]`

- [ ] End-to-end smoke test: submit the canonical Japan brief through the full stack; assert the `PlanCompleteEvent` arrives with a valid `final_itinerary` where `review_verdict.pass = true`
- [x] End-to-end latency test: run the canonical brief 10 times; assert p50 < 60s and p95 < 120s
- [x] Cost audit: run 10 plans; assert mean cost < $0.80; log per-agent cost breakdown
- [ ] SSE reconnect test: disconnect client mid-stream; reconnect; assert state is recoverable [ec EC-14.2]
- [ ] Duplicate submission test: submit same brief twice within 500ms; assert only one generation run starts [ec EC-14.3]

---

### Sprint 6 â€” Observability, Cost Controls & Launch Hardening (Weeks 13â€“14)

**Goal:** The system is production-ready. Observable, cost-controlled, secure, and performing against SLOs.

#### Observability `[BE]` `[INFRA]`

- [ ] Implement distributed trace per request: `trace_id` propagated through all agent calls; per-agent and per-tool spans [arch Â§10.1]
- [ ] Instrument all agent calls with span attributes: `agent_name`, `model_used`, `input_tokens`, `output_tokens`, `cost_usd`, `duration_ms`, `schema_valid` [arch Â§10.1]
- [ ] Instrument all tool calls: `tool`, `provider`, `duration_ms`, `status`, `fallback_used`
- [ ] Write `RunTrace` to Postgres on every plan completion (success or failure) [dm Â§3.4]
- [ ] Set up latency dashboard: p50/p95 overall + per agent; trend over time [arch Â§10.3]
- [ ] Set up cost dashboard: median cost/plan; cost by agent; daily spend [arch Â§10.3]
- [ ] Set up quality dashboard: constraint pass rate; hard failure rate; Review false-pass rate; repair loop rate [arch Â§10.3]
- [ ] Set up funnel dashboard: plans created â†’ delivered â†’ "useful" rating â†’ affiliate click [arch Â§10.3]
- [ ] Configure all 4 alert thresholds with paging [arch Â§10.4]:
  - p95 latency > 120s
  - Constraint pass rate < 90% over 1h
  - Review false-pass rate > 0 (any)
  - Plan completion < 95% over 15m

#### Cost Controls `[BE]`

- [ ] Implement semantic caching for Destination Research: hash `(destination, preferences_sorted, avoidances_sorted)` â†’ check Redis cache (7-day TTL) before dispatching agent [arch Â§6.3]
- [ ] Implement exact caching for FX rates (24h TTL), routing city pairs (7-day TTL), hotel price bands (48h TTL) [arch Â§6.3]
- [ ] Implement hard per-request cost ceiling: monitor running cost in `RunMeta`; if approaching ceiling ($1.20), switch remaining agent calls to cheaper models [arch Â§10.3]
- [ ] Implement free-tier rate limiting: max N plans per session/IP per 24h (N to be decided by Product/Finance pre-launch) [arch Â§12.4, PRD Q5]
- [ ] Tune model routing: confirm Logistics and Budget agents are on mid/fast-tier models; confirm only Orchestrator, Destination Research, and Review are on frontier

#### Security Hardening `[BE]`

- [ ] Prompt injection test: run all 3 prompt injection eval cases (EC-10.1, EC-10.2, EC-10.3) against the live system; confirm all pass
- [ ] Verify all 6 tool adapters apply content sanitization before injecting into agent context [arch Â§12.1]
- [ ] Verify API keys are loaded from secrets manager, never hardcoded or logged
- [ ] Review all log statements: confirm no PII (user briefs stripped of names/emails before logging)
- [ ] Add CORS configuration: allow only the frontend origin
- [ ] Add rate limiting at API gateway level (separate from free-tier plan limit)

#### Production Infrastructure `[INFRA]`

- [ ] Containerize all services: `Dockerfile` for API, Orchestrator service, each worker service
- [ ] Configure autoscaling: worker containers scale on queue depth; Orchestrator scales on active request count [arch Â§11.2]
- [ ] Set up blue/green deployment: new deployments route to blue; eval suite runs automatically; traffic shifts only on green eval gate [arch Â§11.2]
- [ ] Configure Postgres connection pooling
- [ ] Set up Redis Sentinel or cluster for HA
- [ ] Run load test: simulate 10Ã— burst (FIFA/Olympics scenario); assert autoscaling handles it with < 120s p95 [PRD NFR]

#### Phase 0 Final Eval Run `[EVAL]` â˜…

- [ ] Run complete offline eval set (50 cases) on the production-ready system
- [ ] Assert all exit criteria are green:
  - Constraint pass rate â‰¥ 90%
  - Review false-pass rate = 0
  - p50 < 60s
  - p95 < 120s
  - Median cost < $0.80
  - All 23 P0 edge cases pass
  - All 6 canonical cases pass (these block release individually) [eval Â§16]
- [ ] Complete the `Eval Run Record` template [eval Â§18]
- [ ] Decision: Ship / Do not ship / Ship with caveat

#### Phase 0 Component Checklist `[FE]` `[EVAL]`

Verify every item from `design_system.md Â§15` before signing off:

**Screen 1:**
- [ ] TopNavBar + BottomNavBar
- [ ] Split-screen layout
- [ ] Mobile headline overlay
- [ ] Hero text input (border-bottom, auto-resize)
- [ ] Orchestrator status indicator
- [ ] Entity chips with extracting animation + stagger
- [ ] Chip locked state transition
- [ ] "+ Add" dashed chip
- [ ] "CONFIRM & PLAN" CTA
- [ ] Input disabled during parsing

**Screen 2:**
- [ ] Minimal nav
- [ ] "Crafting Itinerary" header
- [ ] Agent Activity panel (3 agents + Review)
- [ ] Status dots + percentage + status text
- [ ] Review Agent pending card + loading bar
- [ ] Skeleton day cards with shimmer + pulsing border
- [ ] Logistics Stream right panel
- [ ] Live Budget Ticker right panel
- [ ] Review pass â†’ transition to Screen 3

**Screen 3:**
- [ ] Full nav restored
- [ ] Trip header (title, description, estimated total)
- [ ] Map component (grayscale â†’ color on hover)
- [ ] Budget Breakdown Card (category bars)
- [ ] Budget Alert (terracotta) + swap CTA
- [ ] Review Verdict Banner (pass / honest gap)
- [ ] Masonry section heading
- [ ] Day cards (variable aspect, grayscale photo, gradient overlay)
- [ ] Day number + title on gradient
- [ ] Crowd/confidence tag on photo
- [ ] Timeline slot system (3 slots per card)
- [ ] Per-slot rationale icon
- [ ] Skeptic Sidebar (all 4 nav items, slide-in, dark overlay)
- [ ] Sidebar backdrop overlay
- [ ] Floating Nudge Input
- [ ] Mobile nav active state ("Active Plan")

---

## Phase 1: V1

**Starts:** After Phase 0 ships  
**Goal:** Convert the trust engine into a product that retains users and generates revenue.

**Exit criteria:**
- [ ] â‰¥ 4% free-to-paid conversion signal measured over 6 weeks post-V1 launch
- [ ] â‰¥ 60% win rate in blind comparative evaluation vs. 2 named competitors on: budget adherence, crowd avoidance, travel-time realism
- [ ] â‰¥ 35% of delivered plans result in at least one affiliate click
- [ ] Comparative eval published externally (SEO + trust content)
- [ ] â‰¥ 15% of completed plans delivered via email or Telegram within 3 months of V1 launch (G6)
- [ ] MCP server used in â‰¥ 100 Claude Desktop / Cursor sessions per month (G6)

**Requirements in scope:** R10 (refine), R11 (map), R12 (affiliate links), R13 (impossible-brief detector), R14 (save/share/export), R20 (MCP server), R21 (OpenAPI/ChatGPT), R22 (Telegram bot), R23 (delivery service)

---

### Epic 1: Interactive Refinement (R10)

**Goal:** User nudges one aspect of the plan; only the affected agents re-run; the itinerary updates in place.

**Why this is first in Phase 1:** The Floating Nudge Input already exists from Phase 0 (wired to a stub). Completing it is the highest-leverage UX improvement and directly enables retention.

- [ ] `[BE]` Implement nudge intent classifier: given a refinement string, identify which constraints are affected â†’ output `{ affected_agents: [], affected_days: [] }` [arch Â§3.5]
  - "Make it cheaper" â†’ Budget + Logistics
  - "More food" â†’ Destination Research (for affected days)
  - "Less walking on day 3" â†’ Logistics (day 3 only)
  - "Replace crowded spots" â†’ Destination Research
- [ ] `[BE]` Implement `PATCH /api/v1/plans/:request_id/refine` full logic: classify nudge â†’ dispatch only affected agents â†’ re-synthesize affected days â†’ run Review â†’ write new version [arch Â§3.5]
- [ ] `[BE]` Implement version management: refinement creates `version: n+1`; prior version preserved in Postgres [dm Â§3.3]
- [ ] `[BE]` Implement rapid-nudge queue: only one refinement active per `request_id`; subsequent nudges queued [ec EC-11.3]
- [ ] `[BE]` Implement refinement feasibility check: if nudge makes constraints impossible, surface counter-proposal before dispatching [ec EC-11.1]
- [ ] `[FE]` Wire Floating Nudge Input to live refinement API; show `"Applying your changes..."` state
- [ ] `[FE]` Implement in-place itinerary update: only re-render affected day cards (not the full page); affected cards show `agent-writing` pulse during re-run
- [ ] `[FE]` Implement version switcher: `"â† Previous Version"` link appears after first refinement; lets user revert
- [ ] `[EVAL]` Add 5 refinement eval cases: each starting from the canonical Japan plan + a specific nudge; assert only the targeted section changes; assert original constraints preserved [eval Â§9, ec EC-11.1â€“EC-11.4]

---

### Epic 2: Map View (R11)

**Goal:** Visual geographic route of the itinerary, increasing credibility and reducing the "is this realistic?" skepticism.

- [ ] `[BE]` Add geocoordinates to `Recommendation` and `StaySegment` objects: use `places_lookup` result coordinates; fallback to city-center coordinates from static table
- [ ] `[BE]` Implement `GET /api/v1/plans/:request_id/map` endpoint returning GeoJSON: points for each recommendation and stay area; LineString for inter-city transit legs
- [ ] `[FE]` Implement full interactive map component (replace the current static image placeholder): render recommendation pins, stay-area zones, and transit arcs
- [ ] `[FE]` Map pin variants: temple pin (Sage icon), food pin (Fork icon), stay pin (Bed icon), transit arc (dashed line with Shinkansen icon) â€” all in the design system's carbon/terracotta/sage palette
- [ ] `[FE]` Map/list toggle: toggle button in the itinerary header switches between map view and day-card list view
- [ ] `[FE]` Clicking a map pin scrolls the day-card list to the corresponding block and highlights it for 2s
- [ ] `[FE]` Grayscale-to-color treatment on map (same as the current static map placeholder): full color on hover/interaction [ds Â§8.15]

---

### Epic 3: Affiliate / Booking Links (R12)

**Goal:** Every plan generates affiliate revenue opportunity. Outbound clicks are tracked for attribution.

**Prerequisite:** BD + Legal sign-off on partner terms and disclosure requirements [PRD Q4].

- [ ] `[BE]` Implement `AffiliateService`: given an `ItineraryBlock` with `item_type`, `item_name`, and `city`, generate a partner deep-link URL (hotel/activity/restaurant) with an affiliate tag
- [ ] `[BE]` Implement `POST /api/v1/events/booking-click` fully: write `BookingClick` record to Postgres with `click_id`, `partner`, `item_name`, `city`, `request_id`, `user_id` [dm Â§3.5]
- [ ] `[BE]` Add `booking_url` field to `ItineraryBlock` objects during synthesis for bookable items (hotels, activities with booking capability)
- [ ] `[FE]` Add "Book this" CTA to each `TimelineSlot` where `booking_url` is non-null: outlined carbon button, small, right-aligned in the slot
- [ ] `[FE]` Add hotel "Book" CTA to `StaySegment` cards
- [ ] `[FE]` Fire `booking-click` API event on every outbound link click; ensure click is tracked before redirect
- [ ] `[FE]` Add affiliate disclosure: small legal note in plan footer ("Some links are affiliate partnerships. This doesn't affect our recommendations.")
- [ ] `[EVAL]` Measure baseline affiliate CTR on beta users: assert â‰¥ 35% of plans have at least one booking click within 7 days

---

### Epic 4: Impossible Brief Detector (R13)

**Goal:** Surface a counter-proposal immediately when the brief can't be satisfied, rather than letting the system silently fail or produce garbage.

This is partially implemented in Phase 0 (feasibility pre-check at parse time). Phase 1 makes it more sophisticated and surfaces it more gracefully to the user.

- [ ] `[BE]` Expand feasibility pre-check: add more destination-specific price floors (not just generic ratio checks); use destination tier from KB
- [ ] `[BE]` Improve counter-proposal generation: use LLM to generate 2â€“3 natural-language alternatives, each with adjusted `Constraints` and a one-line explanation
- [ ] `[BE]` Add post-worker feasibility check: if all three workers return and the Budget agent's Phase 1 rough total already exceeds 150% of budget, abort before synthesis and surface counter-proposals [ec EC-2.1]
- [ ] `[FE]` Implement dedicated infeasibility screen (not just chips with an error state): clear serif headline ("We couldn't fit this in your budget"), explanation, two or three option buttons [ds Â§8.17]
- [ ] `[FE]` Each counter-proposal option is a tappable card that pre-fills new constraint chips â†’ user can tweak and resubmit in one tap
- [ ] `[EVAL]` Add 3 more impossible-brief eval cases; assert all trigger the counter-proposal flow with specific, useful alternatives

---

### Epic 5: Save / Share / Export (R14)

**Goal:** Remove the "copy to a doc" friction that reviewers cite against competitors.

- [ ] `[BE]` Implement save: link `trip_request` to authenticated `user_id` when user logs in after generating anonymously [ec EC-14.4]
- [ ] `[BE]` Implement share link: `POST /api/v1/plans/:request_id/share` â†’ generate unique `share_token`; set `share_expires_at` (e.g., 90 days); write to `itineraries` table [dm Â§3.3]
- [ ] `[BE]` Implement `GET /api/v1/plans/share/:share_token` â†’ resolve to `itinerary_id`; serve the itinerary (read-only, no auth required)
- [ ] `[BE]` Implement share-after-refinement: share link points to the specific version that was shared; refinements create new versions that don't retroactively change share links [ec EC-11.4]
- [ ] `[BE]` Implement PDF export: render `final_itinerary` as a styled PDF (server-side using a headless renderer or a PDF library); endpoint `POST /api/v1/plans/:request_id/export?format=pdf`
- [ ] `[FE]` Add share button to itinerary header: copies share URL to clipboard; shows "Copied!" confirmation toast
- [ ] `[FE]` Add "Export PDF" button in the Skeptic Sidebar footer (already in design system) [ds Â§8.13]
- [ ] `[FE]` Implement `GET /plans/share/:token` route: load the shared itinerary; render as read-only view (no nudge input, no refinement)
- [ ] `[FE]` Implement saved plans list: `GET /api/v1/users/:user_id/plans` â†’ render as a simple card list on the "Itineraries" nav link destination

---

### Epic 6: Comparative Eval Published (Phase 1 gate)

**Goal:** Publish external evidence that Voyager AI outperforms incumbents on budget adherence, crowd avoidance, and travel-time realism. This is the brand-building and SEO play.

- [ ] `[EVAL]` Select 10 briefs covering: tight budget, crowd-averse iconic landmarks, multi-city logistics, obscure destination, long trip
- [ ] `[EVAL]` Run the same 10 briefs through Voyager AI and 2 named competitors; collect all outputs
- [ ] `[EVAL]` Blind human rating: 5+ raters evaluate each anonymized pair of plans on 6 dimensions from `ai_evals.md Â§14`
- [ ] `[EVAL]` Compute win rate per dimension; assert â‰¥ 60% win on budget adherence, crowd avoidance, and travel-time realism
- [ ] `[EVAL]` Write public-facing comparative eval post with methodology, briefs, anonymized outputs, and scores â€” this is the SEO content play [PRD Â§9.6]
- [ ] `[EVAL]` Establish regression baseline: these 10 briefs become canonical cases; any future model/prompt change that drops win rate by > 10% blocks release

---

### Epic 7: Delivery Service Core (Sprint 7)

**Goal:** After a plan completes, users can request the full itinerary sent to their email and/or Telegram. This sprint ships the backend delivery pipeline and the frontend CTA banner that triggers it.

**Exit criteria:**
- [ ] `POST /api/v1/plans/{request_id}/delivery` returns `delivery_id` within 200ms
- [ ] Email arrives within 60s with correct HTML layout and PDF attachment in Gmail and Outlook
- [ ] Telegram message arrives within 60s when bot has been started by the user
- [x] PDF renderer failure/OOM falls back to text-only PDF without crashing the worker
- [ ] Orphan recovery re-enqueues `rendering` rows > 5min old on worker restart
- [ ] All EC-19.x tests pass

**Tasks:**

- [ ] `[BE]` **Migration 007** â€” Create `delivery_requests` table (id, request_id FK, email, telegram_chat_id, status, attempts, last_error, queued_at, rendering_started_at, sending_started_at, delivered_at, channels_requested, channels_delivered, created_at, updated_at); partial index on `status IN ('queued','rendering','sending')`
- [ ] `[BE]` **Migration 008** â€” Create `delivery_logs` table (id, delivery_id FK, attempt, channel, status, error_message, provider_response JSONB, duration_ms, created_at)
- [ ] `[BE]` **Migration 009** â€” `ALTER TABLE trip_requests ADD COLUMN delivery_email TEXT, delivery_telegram_chat_id TEXT, delivery_requested_at TIMESTAMPTZ`
- [ ] `[BE]` `DeliveryService.queue_delivery(request_id, email?, telegram_chat_id?)` â€” validate plan exists + `status='complete'`, validate â‰¥1 channel, check rate limit (`delivery:count:{request_id}` Redis counter TTL 1h, max 3), write `delivery_requests` row, LPUSH to `delivery:queue`
- [ ] `[BE]` `POST /api/v1/plans/{request_id}/delivery` â€” call `queue_delivery()`, publish `DeliveryRequestEvent` to Redis pub/sub (triggers SSE to frontend), return `DeliveryResponse { delivery_id, queued_for, status: "queued", estimated_delivery_seconds: 30 }`; return 409 if plan not complete, 429 if rate limited
- [ ] `[BE]` `GET /api/v1/plans/{request_id}/delivery/{delivery_id}` â€” return `DeliveryStatusResponse { status, queued_at, delivered_at, error, channels }`
- [ ] `[BE]` Delivery worker background `asyncio.Task` â€” BRPOP from `delivery:queue`; fetch `PlanState` from Postgres; set `status='rendering'`; call `PDFRenderer.render()`; set `status='sending'`; call `EmailSender.send()` and/or `TelegramDeliverySender.send()`; set `status='delivered'` + publish `DeliveryConfirmedEvent`; write `delivery_logs` row per attempt
- [ ] `[BE]` Retry logic â€” on transient failure: push to `delivery:delayed_queue` ZSET (score=retry_at epoch), max 3 attempts; separate scheduler task moves due items back to `delivery:queue`; hard failures (Resend 422, Telegram 403) are NOT retried
- [ ] `[BE]` Orphan recovery â€” at FastAPI startup: scan `delivery_requests` for `status='rendering'` rows with `rendering_started_at < now() - 5min`; reset to `queued`, increment `attempts`, re-enqueue
- [x] `[BE]` `PDFRenderer` (`delivery/pdf_renderer.py`) - renders cross-platform PDFs with `fpdf2`; retains optional `_render_html_to_pdf()` and `_text_only_pdf()` compatibility helpers for fallback tests and constrained environments
- [ ] `[BE]` `pdf_base.jinja2` â€” A4, `page-break-before: always` between days, full CSS + `@font-face`, "PLAN VERIFIED âœ“" badge on cover in sage-safe green
- [ ] `[BE]` `email_html.jinja2` â€” 7-section layout; **inline CSS only** (no `<style>` blocks); `<table>` for all layout (no flex/grid); 600px max-width; sections: header band â†’ trip summary â†’ budget breakdown (table-based bars) â†’ day-by-day slots â†’ stay & transport â†’ caveats box â†’ CTA button + footer; Georgia/Arial font fallbacks
- [ ] `[BE]` `EmailSender` (`delivery/email_sender.py`) â€” Resend Python SDK; `from: "Voyager AI <plans@voyager.ai>"`; subject: `Your [Destination] Itinerary â€” [Duration] Days`; HTML body + PDF attachment; on 422 hard bounce: mark `failed`, log, do NOT retry
- [ ] `[BE]` `TelegramDeliverySender` (`delivery/telegram_sender.py`) â€” sends pre-formatted MarkdownV2 itinerary messages + `send_document()` PDF to `telegram_chat_id`; on 403 "bot not started": mark `failed`, log, do NOT retry; still attempts email channel if configured
- [ ] `[BE]` Add `DeliveryRequestEvent` and `DeliveryConfirmedEvent` to SSE pub/sub pipeline (see `data_model.md Â§8`)
- [ ] `[FE]` Delivery CTA banner â€” appears when `DeliveryRequestEvent` fires; states: Default (shows "Email me" + "Send to Telegram" + "Skip") â†’ Email-input (text field + validate) â†’ Telegram-instruction â†’ Confirmed â†’ Dismissed; no border-radius; stacks vertically on mobile; Tailwind classes only
- [ ] `[EVAL]` EC-19.1 (OOM fallback), EC-19.2 (hard bounce no-retry), EC-19.3 (Telegram 403 no-retry), EC-19.4 (rate limit 429), EC-19.5 (orphan recovery), EC-19.6 (plan not found) tests
- [ ] `[EVAL]` End-to-end delivery integration test: complete plan â†’ request delivery â†’ verify email HTML + PDF + Telegram message all arrive

---

### Epic 8: MCP Server + OpenAPI (Sprint 8)

**Goal:** Expose all trip-planning capabilities as MCP tools for Claude Desktop, Claude Code, and Cursor (stdio transport), and as a ChatGPT-compatible OpenAPI 3.1 spec for Custom GPT Actions.

**Exit criteria:**
- [ ] All 5 MCP tools callable from Claude Desktop with no errors
- [ ] `/openapi.json` imports into ChatGPT GPT builder without import errors
- [x] CI gate blocks deploy if OpenAPI spec fails import validation
- [x] All EC-17.x tests pass
- [ ] Manual Claude Desktop + ChatGPT GPT builder verification recorded in eval log

**Tasks:**

- [ ] `[BE]` `tools.py` â€” define all 5 MCP tools with full JSON schemas:
  - `plan_trip(brief: str, budget_usd?: float, duration_days?: int, cities?: list[str])` â†’ `{ request_id, status, constraints, feasibility, estimated_completion_seconds, poll_hint }`
  - `get_plan_status(request_id: str)` â†’ `{ status, agents, progress_pct, elapsed_seconds, itinerary_ready }`
  - `get_itinerary(request_id: str, version?: int)` â†’ `{ itinerary | null, budget_breakdown, review_verdict, itinerary_text }`; `itinerary_text` is pre-rendered plain text for LLM consumption; if plan in-progress, return null + poll guidance (never error)
  - `refine_plan(request_id: str, nudge: str)` â†’ `{ new_request_id, original_request_id, nudge_interpreted_as, affected_agents, status, poll_hint }`
  - `request_delivery(request_id: str, email?: str, telegram_chat_id?: str)` â†’ `{ delivery_id, queued_for, status, estimated_delivery_seconds }`; requires at least one of email or telegram_chat_id
- [ ] `[BE]` All tool responses are `TextContent` (JSON string); on errors, return readable guidance â€” never raw exceptions (e.g. "Backend not reachable at localhost:8000. Start the Voyager AI server first.")
- [ ] `[BE]` `VoyagerMCPServer` (`mcp/server.py`) â€” dual transport:
  - **stdio**: `python -m mcp.server_stdio` entry point in `/mcp/server_stdio.py`; makes HTTP calls to `VOYAGER_API_BASE_URL` (default `http://localhost:8000`); does NOT touch Redis/Postgres directly
  - **HTTP/SSE**: mounted at `/mcp/v1` via FastAPI Starlette adapter; shares `tools.py`
- [ ] `[BE]` Mount `/mcp/v1` routes on FastAPI app: `GET /mcp/v1` (capabilities), `POST /mcp/v1/tools/call` (invocation), `GET /mcp/v1/sse` (long-lived SSE connection)
- [ ] `[BE]` `/mcp/server_stdio.py` â€” standalone entry point for Claude Desktop config: `{ "mcpServers": { "voyager-ai": { "command": "python", "args": ["-m", "mcp.server_stdio"], "env": { "VOYAGER_API_BASE_URL": "http://localhost:8000" } } } }`
- [ ] `[BE]` `openapi_patch.py` â€” post-processes `/openapi.json` at FastAPI startup:
  1. Add explicit `operationId` to every plan route: `createPlan`, `getPlanStatus`, `streamPlan`, `refinePlan`, `requestDelivery`, `getDeliveryStatus`
  2. Add explicit `servers:` block with production URL
  3. Replace `anyOf: [Type, null]` with clean optional schemas (ChatGPT rejects `anyOf` with null)
  4. Add single-paragraph `description` to every endpoint (ChatGPT uses these for tool routing)
  5. Ensure no `$ref` cycles in response schemas
- [x] `[BE]` CI gate â€” import test script: fetch `/openapi.json`, run `openapi-spec-validator` + a ChatGPT-spec schema check; block deploy on failure (EC-17.5)
- [x] `[EVAL]` EC-17.1 (`get_itinerary` on in-progress plan), EC-17.2 (infeasible brief returns counter-proposals), EC-17.3 (stdio can't reach backend), EC-17.4 (`request_delivery` before plan complete â†’ 409), EC-17.5 (OpenAPI CI gate) tests
- [ ] `[EVAL]` Manual verification: Claude Desktop `plan_trip` â†’ `get_plan_status` polling â†’ `get_itinerary`; ChatGPT GPT builder import of `/openapi.json`; record both in eval run log

---

### Epic 9: Telegram Bot Foundation (Sprint 9)

**Goal:** Ship a Telegram bot that accepts a trip brief, streams live progress by editing a single message in-place, and transitions to the delivery collection state when planning completes. FSM state is stored in Redis per chat ID.

**Exit criteria:**
- [ ] `/start` and `/plan` commands work from Telegram
- [ ] Constraints confirmation inline keyboard correctly reflects parsed constraints
- [ ] Progress message edits in-place as SSE events arrive (2s debounce)
- [ ] SSE disconnect triggers 3Ã— retry then falls back to polling every 5s (never freezes)
- [ ] EC-18.1 (new brief during PLANNING blocked), EC-18.2 (SSE drop recovery), EC-18.3 (Telegram 429 retry) tests pass

**Tasks:**

- [ ] `[BOT]` `/telegram_bot/` directory, `Dockerfile` (Python 3.12-slim, no root), `requirements.txt` (`python-telegram-bot[webhooks]>=21`, `aiohttp`, `redis[asyncio]`, `python-dotenv`)
- [ ] `[BOT]` `fsm/states.py` â€” `ConversationState` enum: `IDLE, AWAITING_BRIEF, AWAITING_CONSTRAINTS_CONFIRM, PLANNING, COLLECTING_DELIVERY, AWAITING_EMAIL, COMPLETE, REFINING`
- [ ] `[BOT]` `fsm/redis_storage.py` â€” `RedisConversationStorage` implementing PTB `BaseStorage`; key `tg:fsm:{chat_id}` â†’ JSON `{ state, request_id, progress_message_id, version }`; TTL 24h
- [ ] `[BOT]` `bot.py` â€” `Application.builder()` with `RedisConversationStorage`; register `ConversationHandler` with all stateâ†’handler mappings; webhook setup with long-polling fallback
- [ ] `[BOT]` `handlers/start.py` â€” `/start` handler: if `IDLE` or `COMPLETE`, send welcome message with `/plan` prompt; if `COMPLETE`, offer "New plan" or "Refine last plan" inline buttons (EC-18.7)
- [ ] `[BOT]` `handlers/brief.py` â€” `/plan` or free-text in `AWAITING_BRIEF` state: call `POST /api/v1/plans` to parse brief â†’ constraints; display constraints confirmation inline keyboard with "âœ… Confirm & Plan", "âœï¸ Edit Budget", "âœï¸ Edit Cities", "âœï¸ Edit Duration" buttons; transition to `AWAITING_CONSTRAINTS_CONFIRM`
- [ ] `[BOT]` Constraint edit sub-flow â€” each "âœï¸ Edit X" button prompts user to type new value; validate; re-render confirmation keyboard; does NOT start a new `ConversationHandler` â€” uses state machine within `AWAITING_CONSTRAINTS_CONFIRM`
- [ ] `[BOT]` `handlers/planning.py` â€” on "âœ… Confirm & Plan": call `POST /api/v1/plans/{id}/start`; send initial progress message (store `message_id` in FSM); spawn `asyncio.Task` for SSE consumer; transition to `PLANNING`
- [ ] `[BOT]` `formatters/progress.py` â€” builds MarkdownV2 progress message from current agent states; sections: header line + AGENTS rows (â¬œ/â³/âœ… per agent with progress %) + LIVE BUDGET section; all dynamic text passed through `escape_mdv2()` before insertion
- [ ] `[BOT]` SSE consumer task â€” `aiohttp` GET to `GET /api/v1/plans/{request_id}/stream`; on each event: accumulate changes; after 2s debounce window: call `edit_message_text()` with rebuilt progress message; on `plan_complete` event: transition FSM to `COLLECTING_DELIVERY`
- [ ] `[BOT]` SSE reconnect logic â€” if `aiohttp` stream raises or drops: retry with backoff (1s, 2s, 4s) up to 3Ã—; if all retries exhausted: fall back to polling `GET /api/v1/plans/{request_id}` every 5s; on polling fallback, update progress message every 5s from polling response; never leave progress message stale (EC-18.2)
- [ ] `[BOT]` EC-18.1 guard â€” if user sends ANY message (including /plan) while FSM is in `PLANNING` state: reply "â³ Still planning your trip. Type /cancel to stop." and do NOT create a new plan or alter FSM state
- [ ] `[BOT]` `handlers/errors.py` â€” catch all unhandled exceptions; log; send "Something went wrong â€” try again or type /start"; do not expose stack traces
- [ ] `[EVAL]` EC-18.1 (brief during PLANNING), EC-18.2 (SSE drop â†’ fallback), EC-18.3 (Telegram 429 â†’ debounce + retry_after honor) unit + integration tests

---

### Epic 10: Telegram Bot Delivery + Itinerary Formatting (Sprint 10)

**Goal:** Complete the Telegram bot: format and send the full itinerary as a MarkdownV2 message sequence + PDF, collect delivery preferences, handle refinement flow, and add the bot to the production deployment.

**Exit criteria:**
- [ ] Itinerary for a 10-day trip sends as â‰¤ 12 messages + 1 PDF document
- [ ] All dynamic text in MarkdownV2 messages is correctly escaped (no parse errors)
- [ ] Email collection validates and rejects invalid addresses in-state
- [ ] Full end-to-end: brief via Telegram â†’ itinerary â†’ email delivery arrives with PDF
- [ ] EC-18.4 through EC-18.7 tests pass
- [x] `telegram_bot` container running in docker-compose and Kubernetes manifests

**Tasks:**

- [ ] `[BOT]` `formatters/itinerary.py` â€” `escape_mdv2(text: str) -> str`: escapes all MarkdownV2 special chars `_ * [ ] ( ) ~ # + - = | { } . !`; `split_messages(itinerary: Itinerary) -> list[str]`: splits at day/slot boundaries, never mid-sentence, max 4000 chars per message; if > 20 messages: condense shorter days, summarize days 11+ in a single "Days 11â€“N summary" message
- [ ] `[BOT]` `itinerary.py` â€” message renderers: `render_header(itinerary)` â†’ message 1 (destination, duration, review verdict, estimated total budget); `render_day(day)` â†’ one message per day (slots with time/activity/crowd tag/rationale/estimate); `render_stay_transport(itinerary)` â†’ stay & transport summary table; `render_caveats(itinerary)` â†’ caveats + refinement prompts ("Type /refine to change something")
- [ ] `[BOT]` Crowd tag rendering in MarkdownV2 â€” `ðŸŸ¢ Quiet` / `ðŸŸ¡ Moderate` / `ðŸ”´ Busy` â€” escape dots in estimates (`~\$25`)
- [ ] `[BOT]` `handlers/delivery.py` â€” `COLLECTING_DELIVERY` state: send inline keyboard "ðŸ“§ Email me this plan" | "ðŸ“± Send to Telegram" | "Skip â†’"; on "ðŸ“± Send to Telegram": use `chat_id` from FSM, call `POST /api/v1/plans/{id}/delivery` with `telegram_chat_id`, confirm and move to `COMPLETE`; on "ðŸ“§ Email me this plan": transition to `AWAITING_EMAIL`
- [ ] `[BOT]` `AWAITING_EMAIL` state â€” receive user text; validate `email@domain.tld` format with regex; if invalid: reply "Please enter a valid email address, e.g. name@example.com" and stay in `AWAITING_EMAIL` (EC-18.5); if valid: call `POST /api/v1/plans/{id}/delivery` with email; confirm "âœ“ Delivery queued â€” check your inbox in a minute"; transition to `COMPLETE`
- [ ] `[BOT]` `COMPLETE` state handler â€” `/start` triggers "ðŸ—º Start a new plan or /refine to tweak this one" with inline buttons (EC-18.7)
- [ ] `[BOT]` `REFINING` state â€” `/refine` or nudge text: call `POST /api/v1/plans/{request_id}/refine`; spawn new SSE consumer; update progress message; on complete: re-send updated itinerary messages; return to `COMPLETE`
- [ ] `[BOT]` Send itinerary as message sequence after planning completes: iterate rendered messages list, send each with `send_message()`, then `send_document()` with PDF bytes fetched from `GET /api/v1/plans/{request_id}/pdf` (or generated inline), caption "ðŸ“„ Your complete itinerary â€” PDF version"
- [x] `[BOT]` Webhook setup: `TELEGRAM_WEBHOOK_URL=https://bot.example.com/webhook` at startup; `run_webhook()` registers with 3 bootstrap retries and falls back to `run_polling()` on failure (EC-18.6); log webhook mode in startup output
- [x] `[INFRA]` Add `telegram_bot` service to `docker-compose.yml`: image build from `/telegram_bot/Dockerfile`, env vars (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_URL`, `TELEGRAM_WEBHOOK_PATH`, `VOYAGER_API_BASE_URL`, `REDIS_URL`), depends_on `api` + `redis`
- [x] `[INFRA]` Add `telegram_bot` Deployment + Service to Kubernetes manifests: 1 replica, TCP liveness/readiness probes on the webhook port, resource limits (256Mi RAM, 0.25 CPU)
- [ ] `[EVAL]` EC-18.4 (>20 messages condensed), EC-18.5 (invalid email rejected), EC-18.6 (webhook fallback to polling), EC-18.7 (/start in COMPLETE) tests
- [ ] `[EVAL]` End-to-end test: `/plan` in Telegram â†’ constraints confirm â†’ progress editing â†’ itinerary messages + PDF â†’ email delivery request â†’ email arrives with PDF

---

## Phase 2: V2

**Starts:** After Phase 1 ships  
**Goal:** Expand the system's scope: live pricing, group planning, multilingual, origin flights, in-trip mode, B2B.

**Exit criteria:**
- [ ] Live pricing accuracy: hotel prices within 15% of actual rates on booking
- [ ] B2B pilot contract signed with â‰¥ 1 OTA or corporate travel partner

**Requirements in scope:** R15 (live pricing), R16 (group planning), R17 (multilingual), R18 (origin flights + visa), R19 (in-trip mode)

### Design-For-Now Hooks (Already Built in Phase 0)

These are the choices made in Phases 0â€“1 that make Phase 2 additions non-disruptive:

| V2 Feature | Phase 0 Hook That Enables It |
|:---|:---|
| Live pricing | `ToolAdapter.hotel_data()` is already an interface; swap `FallbackToolAdapter` with a live OTA adapter [arch Â§6.1, PRD R15] |
| Group planning | `constraints.travelers` field exists and is stored; itinerary data model doesn't assume `travelers == 1` [dm Â§2.2] |
| Multilingual | Prompts are externalized in template files, not hardcoded; swap template files per locale [PRD R17] |
| Origin flights + visa | Orchestrator's `dispatch_workers()` accepts a list of agents; add `OriginFlightsAgent` and `VisaAgent` to the list [arch Â§13] |
| In-trip mode | Plans are persisted with `request_id` and versioned; re-openable on any device [arch Â§5.2, PRD R19] |
| B2B/API | REST API is already designed; add API key auth and usage-based billing tier [arch Â§7.1] |

### Phase 2 Epics (Direction Only â€” Detailed Sprint Planning at Phase 1 Close)

#### Epic R15: Live Pricing

- Implement `OTAToolAdapter` for at least 2 hotel aggregator APIs
- Budget agent Phase 2 uses live rates when available; falls back to estimates if live call fails
- UI distinguishes confirmed prices from estimates: remove `(est.)` label for confirmed prices; add "Price as of [timestamp]" note
- Add "Price changed" alert if re-opening a saved plan and prices have shifted significantly
- Evaluate pricing accuracy: â‰¤ 15% delta between displayed and actual booking price

#### Epic R16: Group / Collaborative Planning

- Add `group_members: GroupMember[]` to `Constraints` (schema stub exists as `travelers: number`)
- Implement shared itinerary view: multiple users can view and comment on the same plan
- Implement cost-split breakdown: total per-person by category
- Implement collaborative chip editing: any group member can suggest a constraint change; change goes into a "proposed" state until the trip owner confirms

#### Epic R17: Multilingual Output

- Externalize all agent prompt templates into locale-specific files (e.g., `prompts/en/destination_research.txt`, `prompts/ja/destination_research.txt`)
- Implement locale detection from user preference or browser `Accept-Language`
- Translate the final `Itinerary` output; keep all monetary/numeric fields locale-formatted
- Translate the frontend UI strings (i18n framework)

#### Epic R18: Origin-Country Flights + Visa

- Implement `OriginFlightsAgent` (new worker): given origin city + destination + dates + budget, return flight options with cost
- Implement `VisaAgent` (new worker): given passport nationality + destination, return visa requirements (entry type, cost, processing time) from a KB; always surface official embassy link; never give legal advice
- Add both to Orchestrator's `dispatch_workers()` list
- Extend budget breakdown: add `flights` and `visa` categories
- Extend Review hard checks: if origin flight required, verify a `FlightSegment` is present

#### Epic R19: In-Trip Companion / Re-Planning

- Add "I'm traveling now" mode: unlock active plan; user can mark days as complete; view upcoming days only
- Implement re-planning trigger: "Day 3 got rained out â€” what should I do instead?" â†’ Destination Research re-runs for that day only, filtered by weather-resilient activities
- Mobile-optimized view: simplified read-only itinerary view optimized for on-the-go use

#### Epic B2B / API

- Add `api_key` auth scheme alongside JWT
- Implement usage-based billing: track `plans_generated` per API key; bill at $X per 1,000 plans
- Rate limiting per API key
- API documentation (OpenAPI spec) published
- Partner onboarding flow

---

## Cross-Cutting Workstreams

These run across all phases. They are not one-time tasks â€” they are ongoing practices.

### Eval Maintenance

After every PR that touches a prompt, model config, tool adapter, or orchestration logic:
1. Run the offline eval set (automated in CI)
2. Assert no regression on canonical cases
3. Assert constraint pass rate â‰¥ 90%
4. Update the `Eval Run Record` and commit it to `/evals/runs/`

When adding a new feature, add at least 2 new eval cases covering it before the feature merges.

### Cost Monitoring

Weekly cost review:
- Median cost per plan (from `run_traces`)
- Cost by agent (identify drift)
- Cache hit rates (destination research, routing, hotel)
- Actions if median cost > $0.80: tighten caching TTLs, consider model routing changes

### Model Management

Each new major model release:
1. Benchmark on the full eval set under the new model
2. Compare constraint pass rate, p50 latency, cost per plan
3. Ship only if pass rate â‰¥ current baseline; revert otherwise
4. Update the model ID in config (not hardcoded in agent code)

### Security Scanning

- Monthly: re-run all prompt injection test cases (EC-10.1â€“EC-10.3)
- On any new tool adapter: run injection test suite for that tool
- On any new web-fetching capability: verify content sandboxing

---

## Risk Register

| Risk | Likelihood | Impact | Mitigation | Trigger for escalation |
|:---|:---|:---|:---|:---|
| **Review agent produces false passes** | Low | P0 (destroys core promise) | Orchestrator double-check in code; offline eval monitors false-pass rate | Any non-zero false-pass in production |
| **Compute cost exceeds $0.80/plan at launch scale** | Medium | High | Caching (destination research), model tiering, cost ceiling per request | Median cost > $0.90 over 24h |
| **Tool provider outage (search/maps/hotel)** | High | Medium | Fallback adapters for all 6 tools; degraded plan is still delivered | Any tool error rate > 20% over 15m |
| **p50 latency > 60s** | Medium | Medium | Parallel fan-out already designed; semantic caching; profile slow agents | p50 > 75s in staging |
| **Eval set not representative enough** | Medium | High | 14 category types across 50 cases; add cases aggressively as edge cases are found in production | Any production edge case not covered by eval set â†’ add immediately |
| **Prompt injection via web content** | Low | P0 | Content sandboxing in all adapters; Review budget check as secondary catch | Any case where a web-fetched constraint override reaches `final_itinerary` |
| **Model API downtime** | Low | High | No single-provider dependency; architect model calls through a routing layer that can switch providers | Any LLM provider error rate > 10% over 5m |
| **Affiliate partner dependency** | Medium | Medium | Multiple partners from launch; planner value stands alone without booking links | Any partner that drives > 40% of clicks goes offline |
| **Free-tier abuse inflating costs** | Medium | Medium | Rate limits per session/IP; cost ceiling per request; abuse pattern detection | Free-tier cost per session > 3Ã— pro-tier average |
| **Email deliverability / spam filtering** | Medium | High | Send via Resend with SPF/DKIM/DMARC configured; monitor bounce rate; hard bounces are not retried (EC-19.2) | Bounce rate > 5% or spam complaint rate > 0.1% over 7 days |
| **Telegram Bot API changes or outage** | Low | Medium | Webhook + long-polling fallback (EC-18.6); bot process is isolated â€” API outage does not affect web app; pin `python-telegram-bot` version | Any PTB library major version bump or Telegram Bot API deprecation notice |
| **PDF renderer memory exhaustion at scale** | Medium | High | `fpdf2` is the primary renderer; renderer failure/OOM triggers text-only PDF fallback (EC-19.1) | Any PDF render OOM in production; p95 render time > 30s |

---

## Open Questions â€” Resolution Timeline

From PRD Â§14, with phase deadlines:

| Question | Must resolve by | Who | Consequence of not resolving |
|:---|:---|:---|:---|
| Q1: Provider selection (search/maps/hotel) | Sprint 0 start | Eng + Finance | Cannot implement live tool adapters; blocks all worker agents |
| Q6: Build vs. buy on orchestration framework | Sprint 0 start | Eng | Cannot scaffold the backend; blocks everything |
| Q2: Estimated pricing acceptable for V1? | Phase 1 planning | Product | Determines whether live pricing moves to Phase 1 instead of Phase 2 |
| Q3: Preference/crowd threshold definitions | End of Sprint 5 | Product + Data | Needed to finalize Review agent soft check rubric and set the right eval thresholds |
| Q4: Affiliate partner terms | Before Epic 3 starts | BD + Legal | Epic 3 (affiliate links) cannot ship; affiliate tracking cannot be implemented |
| Q5: Free-tier plan limits | Before Phase 0 launch | Product + Finance | Cannot configure rate limits; cost could run away at launch |
| Q7: Data retention window | Before Phase 1 launch | Legal + Eng | Cannot set Redis TTLs or Postgres archival policies with confidence |
| Q8: Email delivery provider | Before Epic 7 starts | Eng + Finance | Cannot implement `EmailSender`; Resend is the current default but needs account + domain verification before Sprint 7 |
| Q9: Telegram bot hosting model | Before Epic 9 starts | Eng + DevOps | Webhook requires a public HTTPS endpoint; if Render/Fly.io hosting not finalized, must fall back to long-polling (reduces reliability) |
| Q10: PDF renderer | Decided in current code | Eng | `fpdf2` is the current primary renderer for Windows-friendly local/dev reliability; WeasyPrint helpers remain optional compatibility/fallback code |

---

## Pre-Launch Checklist (Phase 0)

From `ai_evals.md Â§19` + architecture and security requirements:

### Engineering
- [ ] All hard checks implemented in code (not LLM): `check_duration`, `check_cities`, `check_budget`, `check_intercity_transport`, `check_output_completeness`, `check_budget_arithmetic`
- [ ] Review Agent returns structured JSON (`ReviewVerdict` schema)
- [ ] Repair loop capped at 2 retries â€” enforced in Orchestrator code, not just the prompt
- [ ] Budget arithmetic computed in code â€” never delegated to LLM alone
- [ ] All major recommendations include `rationale` and `source` / `confidence` fields
- [ ] Tool failures produce labeled degraded output â€” not error pages
- [ ] Prompt injection tests pass (EC-10.1, EC-10.2, EC-10.3)
- [x] Offline eval set passes all release gates (â‰¥ 90% constraint pass, zero false passes, all canonical cases green)
- [ ] Observability: distributed traces active; cost/latency/quality dashboards live; all 4 alert thresholds configured

### Frontend
- [ ] All 35 component checklist items verified across 3 screens
- [ ] `$0`, `NaN`, `undefined`, empty string never displayed in any budget or cost field
- [ ] `PLAN VERIFIED âœ“` badge only shown when `final_status === "complete"` AND `review_verdict.pass === true`
- [ ] Degraded plan state shows neutral badge + caveats (never verified badge)
- [ ] Floating Nudge Input present and wired (even if refinement is stub in Phase 0)
- [ ] All animations respect `prefers-reduced-motion` media query

### Security
- [ ] API keys in secrets manager â€” none hardcoded
- [ ] CORS limited to frontend origin
- [ ] Input max-length validation on `user_brief` (5,000 chars)
- [ ] PII stripped from logs
- [ ] Affiliate disclosure present in plan footer

### Business
- [ ] Free-tier rate limits configured
- [ ] Cost ceiling per request set
- [ ] Anonymous session works (no signup required to generate first plan)
- [ ] User data deletion path implemented

### Delivery Service (Phase 1 gate)
- [ ] `delivery_requests` and `delivery_logs` tables created (migrations 007â€“008 applied)
- [ ] `trip_requests` delivery columns applied (migration 009)
- [ ] Email domain configured with SPF, DKIM, and DMARC records; Resend API key in secrets manager
- [ ] PDF renders correctly in A4 with page breaks; "PLAN VERIFIED âœ“" badge visible
- [ ] Email HTML renders without broken layout in Gmail, Apple Mail, and Outlook
- [x] PDF renderer failure/OOM fallback produces valid text-only PDF (not a crash)
- [ ] Orphan recovery tested: kill worker mid-render, verify row resets to `queued` on restart
- [ ] Rate limit 3/hr/plan enforced (EC-19.4)
- [ ] `DeliveryRequestEvent` and `DeliveryConfirmedEvent` appear correctly in frontend SSE stream
- [ ] Delivery CTA banner displays after `DeliveryRequestEvent` fires; "Skip" dismisses permanently for session

### MCP Server (Phase 1 gate)
- [ ] All 5 MCP tools return `TextContent` (not raw dicts or exceptions) in all error paths
- [ ] stdio transport works: Claude Desktop config tested; `plan_trip` â†’ `get_plan_status` â†’ `get_itinerary` round-trip succeeds
- [ ] `/mcp/v1` HTTP/SSE transport responds to capabilities request
- [ ] `/openapi.json` imports into ChatGPT GPT builder without errors
- [x] CI gate script runs in pipeline and blocks deploy on spec validation failure (EC-17.5)
- [ ] `VOYAGER_API_BASE_URL` env var respected by stdio server; human-readable error on unreachable backend (EC-17.3)

### Telegram Bot (Phase 1 gate)
- [ ] Bot deployed with webhook; webhook URL is HTTPS with valid cert
- [ ] Long-polling fallback activates automatically if webhook registration fails 3Ã— (EC-18.6)
- [ ] FSM state persists in Redis with 24h TTL; bot recovers gracefully after restart
- [ ] Progress message edits in-place: 2s debounce enforced (no Telegram 429 errors in load test)
- [ ] SSE drop triggers retry â†’ polling fallback; progress message never freezes (EC-18.2)
- [ ] New brief during PLANNING state is blocked with helpful message (EC-18.1)
- [ ] All MarkdownV2 messages parse correctly (no "can't parse entities" errors from Telegram API)
- [ ] Itinerary for 14-day trip stays â‰¤ 20 messages; PDF document always sent (EC-18.4)
- [ ] Email validation rejects malformed addresses in AWAITING_EMAIL state (EC-18.5)
- [ ] Bot container in Kubernetes passes liveness probe; resource limits set (256Mi RAM, 0.25 CPU)

