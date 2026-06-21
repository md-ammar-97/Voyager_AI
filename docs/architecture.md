# Architecture: AI Travel Planner â€” Voyager AI
## Multi-Agent System Design

**Version:** 1.0  
**Status:** Authoritative technical reference  
**Derived from:** PRD v1.0, context.md, design_system.md  
**Scope:** Backend orchestration, agent contracts, API, infra, observability, security

---

## Current Implementation Notes

**Last reconciled with code:** 2026-06-20 PT / 2026-06-21 UTC

- The FastAPI app currently exposes plan generation plus routers for events, group collaboration, in-trip features, B2B API keys, and MCP/OpenAPI integration.
- Plan streaming sends an initial `state_snapshot`, emits heartbeat comments during idle periods, closes cleanly on terminal states, and is paired with frontend polling. `StreamingScreen` now hands completed plan state to `ItineraryScreen`, avoiding same-route reload stalls.
- Redis remains the live working state for generation, but completed plans are also recovered from the persisted `itineraries.plan_state` row where supported, including cost-split fallback.
- The durable run metadata field in code is `run_meta`, not `_meta`. Older examples that still mention `_meta` describe the original design and should be migrated when edited.
- PDF generation is primarily `fpdf2` for Windows-friendly rendering. Optional WeasyPrint compatibility helpers remain as fallbacks, not the main production path.
- MCP surfaces include HTTP endpoints under `/mcp/v1` and a stdio server at `mcp/server_stdio.py`.
- Several Phase 2 surfaces are already present as code paths, but provider correctness and production readiness still require live contracts, credentials, and operational verification.

---

## 1. System Overview

### 1.1 The Core Architectural Bet

A **verification-first multi-agent architecture** produces measurably more trustworthy itineraries than a single monolithic prompt. The architecture is not chosen for novelty â€” it is chosen because the product's core promise (constraint satisfaction) maps cleanly onto a structure where:

- Independent sub-problems run in parallel (cutting latency)
- A dedicated verification gate enforces the promises before anything reaches the user
- Targeted repair replaces failed sub-components without restarting the whole plan

### 1.2 Pattern: Supervisor / Worker with Terminal Verification Gate

```
                         â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
  user brief â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â–ºâ”‚         ORCHESTRATOR         â”‚
                          â”‚  â€¢ parse constraints         â”‚
                          â”‚  â€¢ create shared state       â”‚
                          â”‚  â€¢ delegate to workers       â”‚
                          â”‚  â€¢ synthesize draft          â”‚
                          â”‚  â€¢ drive repair loop         â”‚
                          â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                     â”‚  fan-out (parallel)
         â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
         â–¼           â–¼               â–¼              â–¼              â–¼
  â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
  â”‚DESTINATION â”‚ â”‚LOGISTICS â”‚ â”‚ BUDGET   â”‚ â”‚ ORIGIN   â”‚ â”‚  VISA    â”‚
  â”‚ RESEARCH   â”‚ â”‚stay/transâ”‚ â”‚ Phase 1  â”‚ â”‚ FLIGHTS  â”‚ â”‚          â”‚
  â”‚what+where  â”‚ â”‚day sched.â”‚ â”‚(rough)   â”‚ â”‚(optional)â”‚ â”‚(optional)â”‚
  â””â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”˜ â””â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”˜ â””â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”˜ â””â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”˜ â””â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”˜
        â”‚             â”‚             â”‚              â”‚             â”‚
        â”‚             â”‚      â”Œâ”€â”€â”€â”€â”€â”€â”˜ Phase 2      â”‚             â”‚
        â”‚             â””â”€â”€â”€â”€â”€â”€â–º BUDGET (refined)    â”‚             â”‚
        â”‚                    â”‚ after logistics     â”‚             â”‚
        â”‚                    â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜             â”‚
        â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ â”˜
                              â–¼  join (critical: Destination + Logistics done)
                  â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
                  â”‚   ORCHESTRATOR (synthesis)        â”‚
                  â”‚   merge outputs â†’ draft_itinerary â”‚
                  â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                    â–¼
                          â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
                          â”‚     REVIEW       â”‚  â† trust gate
                          â”‚  validate draft  â”‚â—„â”€â”€ targeted repair loop (â‰¤ 2)
                          â””â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                   â–¼
                         final itinerary â†’ user (via SSE)
```

### 1.3 Why This Pattern

| Alternative | Why not chosen |
|:---|:---|
| Single monolithic prompt | Fails predictably: hallucinates prices, blows budget, recommends crowded spots, loses coherence on multi-day trips |
| Single prompt + self-critique | Self-critique improves quality but has no separation of concerns; budget math and taste judgment compete in one context window |
| Sequential chain (no parallelism) | Correct but slow; Destination â†’ Logistics â†’ Budget run serially adds 30â€“40s to p50 latency |
| Multi-agent without Review gate | Faster but produces no trust guarantee; the "pass" verdict is what converts the product from "AI answer" to "plan you can rely on" |

---

## 2. Agent Roster

### 2.1 Orchestrator

**Type:** Supervisor  
**Model tier:** Frontier-class (high reasoning load â€” synthesis and repair logic gate everything)  
**Temperature:** Low (0.1â€“0.2) â€” consistency over creativity  

**Responsibilities:**
- Parse free-text brief into structured `constraints` object
- Validate feasibility at parse time (detect impossible briefs before worker dispatch)
- Show constraints back to user as editable chips; await confirmation
- Create and own the shared plan state object keyed by `request_id`
- Dispatch Destination, Logistics, and Budget workers concurrently
- Wait for all three (with per-agent timeouts); collect outputs
- Synthesize a coherent `draft_itinerary` from the three worker namespaces
- Route the draft to the Review agent
- On Review failure: extract `repair_actions`, dispatch only the targeted agents, re-synthesize
- Enforce the repair cap (max 2 loops); if cap reached, emit honest gap summary
- Write `final_itinerary` to shared state and trigger delivery

**Reads:** `user_brief`, all worker outputs, `review_verdict`  
**Writes:** `constraints`, `draft_itinerary`, `final_itinerary`, repair dispatch instructions  

**Feasibility pre-check (at parse time):**
Before dispatching workers, the Orchestrator evaluates obvious impossibilities:
- `budget / duration_days / num_cities` ratio against rough price floors per destination tier
- Duration vs. city count (e.g., 3 cities in 2 days flagged as likely infeasible)
- If flagged â†’ emit counter-proposal immediately, do not fan out workers

---

### 2.2 Destination Research Agent

**Type:** Worker  
**Model tier:** Frontier-class (taste-matching + crowd reasoning + search synthesis is the hardest subjective judgment call)  
**Temperature:** 0.4â€“0.6 (slightly higher creativity for breadth of discovery, still grounded)  

**Responsibilities:**
- Query web search and/or Places/POI APIs for the requested cities
- Match attractions, neighborhoods, food experiences, and temples to `preferences`
- For each item in `avoidances` (especially "crowds"): actively identify high-crowd POIs and either exclude, replace with quieter alternatives, or flag with off-peak timing
- Assign `crowd_level`: `low`, `medium`, `high` to every recommendation
- Assign `priority`: `must_do`, `nice_to_have`
- Attach a `rationale` (one line explaining the fit) and `source` (URL or data source) to every item
- Distribute recommendations across all requested cities proportionally
- Distinguish `type`: `temple`, `food`, `neighborhood`, `experience`, `accommodation_area`, `transport_hub`

**Reads:** `constraints`, web search results, Places/POI API responses  
**Writes:** `recommendations[]`

**Guardrail:** Never present unsourced exact claims (e.g., exact opening hours, exact admission prices) as facts. Use `confidence: "low"` and surface as estimates.

---

### 2.3 Logistics Agent

**Type:** Worker  
**Model tier:** Mid-tier + deterministic routing/tool logic  
**Temperature:** 0.1â€“0.2 (structured reasoning over tool outputs; creativity not needed)

**Responsibilities:**
- Recommend the best stay area per city based on `preferences`, budget tier, and access to the Destination agent's recommended neighborhoods
- Allocate nights across cities: arrival city gets first night(s); ratio informed by city visit density in `recommendations`
- Identify inter-city transport: mode (Shinkansen, bus, ferry), estimated duration, estimated cost
- Sequence days to minimize geographic backtracking: cluster same-area activities on the same day
- Account for arrival/departure day load (first and last days should be lighter)
- Estimate intra-city travel time per day slot (morning â†’ afternoon â†’ evening transitions)
- Emit a `day_skeleton`: ordered day objects with city, theme, and time blocks (empty of content â€” Orchestrator fills content from Destination recommendations)

**Reads:** `constraints`, maps/transit API, hotel area data, distance/routing data, `recommendations[]` (for area clustering)  
**Writes:** `stay_plan`, `transport_plan`, `day_skeleton`

**Key constraint:** Logistics never plans the same-day city transition without explicitly inserting a `transport_block` between the two cities' activities.

---

### 2.4 Budget Agent

**Type:** Worker  
**Model tier:** Fast/cheap-tier model + code-based arithmetic  
**Temperature:** 0.0â€“0.1 (deterministic cost computation)

**Responsibilities:**
- Run in two phases:
  - **Phase 1 (immediate):** Estimate rough category bands from `constraints` alone â€” no worker dependencies needed
  - **Phase 2 (refined):** After Logistics returns `stay_plan` and `transport_plan`, compute precise line-item totals
- Compute category breakdown: `stay`, `transport`, `food`, `activities`, `buffer`
- Convert all costs to the user's stated currency using FX rate API (fallback: cached daily rate)
- Sum to `estimated_total`; compare against `constraints.budget.amount`
- If `estimated_total > budget.amount`: flag overage, identify the top-cost line item, propose a specific cheaper swap (e.g., "shift stay from Shinjuku to Asakusa: âˆ’$180")
- Label every figure as an estimate with confidence band (`low`, `medium`, `high`)
- Hard budget arithmetic must be done in code, not by the LLM alone

**Reads:** `constraints`, `stay_plan`, `transport_plan`, `recommendations[]` (for activity pricing), FX rate API, price range data  
**Writes:** `budget_breakdown`, `flags[]`, `alternatives[]`

**Budget agent is intentionally cheap:** The LLM component handles interpretation of price signals and generates the human-readable flag/suggestion text. All arithmetic (`sum`, `compare`, `delta`) runs in deterministic code.

---

### 2.5 Review Agent

**Type:** Verifier (the trust gate)  
**Model tier:** Frontier-class â€” a false "pass" is the most damaging failure mode in the product  
**Temperature:** 0.0 (maximally deterministic)

**Responsibilities:**
- Receive `constraints` + `draft_itinerary` + `budget_breakdown`
- Run all hard checks in code (not LLM): duration, city coverage, budget ceiling, inter-city transport presence, output completeness
- Run soft checks using LLM-as-judge with the rubric from `ai_evals.md`: preference alignment, crowd handling, travel-time realism, sourcing quality
- Emit a structured `review_verdict`: pass/fail, per-check results, and `repair_actions` targeted at specific agents
- On pass: emit `review_verdict.pass = true`; Orchestrator proceeds to delivery
- On fail: emit structured repair instructions; Orchestrator dispatches targeted repair

**Critical failure mode:** Emitting `pass = true` on a plan that violates a hard constraint. This is the worst possible Review agent outcome â€” it silently ships a broken plan with the product's "verified" stamp. The hard checks must be code-computed and not rely on the LLM's arithmetic.

**Hard checks (code):**

| Check | Implementation |
|:---|:---|
| Duration | `len(draft.days) == constraints.duration_days` |
| City coverage | `all(city in draft.cities_present for city in constraints.cities)` |
| Budget | `budget_breakdown.estimated_total <= constraints.budget.amount` |
| Inter-city transport | `all transport segments between consecutive cities present in transport_plan` |
| Output completeness | `all(len(day.blocks) >= 3 for day in draft.days)` |

**Soft checks (LLM-as-judge with rubric):** preference alignment, crowd handling, travel-time realism, sourcing quality â€” scored 0â€“5 each.

**Reads:** `constraints`, `draft_itinerary`, `budget_breakdown`, `recommendations[]` (for source metadata)  
**Writes:** `review_verdict`

---

### 2.6 Origin Flights Agent

**Type:** Worker (non-critical â€” failures are swallowed)  
**Epic:** R18  
**Model tier:** None â€” deterministic lookup only (Amadeus OTA adapter or static KB)  

**Responsibilities:**
- Given origin city + destination + approximate travel month, return estimated flight cost range (USD), typical flight duration, and data source
- Uses `OTAToolAdapter` (Amadeus) when credentials are configured; falls back to a static route-cost knowledge base keyed by continent-pair distance tier
- Output is stored as `origin_flights` in plan state; surfaced to the user as a budget context item

**Reads:** `constraints.origin`, `constraints.destination`, `constraints.dates`  
**Writes:** `origin_flights` (FlightSegment)

**Non-critical contract:** If OriginFlightsAgent fails or times out (20s hard timeout), the error is logged at WARNING and the pipeline continues â€” origin flight data is enrichment, not a hard dependency.

---

### 2.7 Visa Agent

**Type:** Worker (non-critical â€” failures are swallowed)  
**Epic:** R18  
**Model tier:** None â€” deterministic lookup only (DB cache + static knowledge base)  

**Responsibilities:**
- Given passport nationality + destination country, return entry type (`visa_free`, `e_visa`, `schengen_visa`, `visa_required`, `visa_on_arrival`), cost (USD), processing days, and caveats
- Checks a DB-cached visa requirements table first; falls back to a curated static snapshot derived from IATA/Timatic data
- Never calls an external visa API without explicit configuration

**Reads:** `constraints.passport_nationality`, `constraints.destination`  
**Writes:** `visa_result` (VisaResult)

**Non-critical contract:** If VisaAgent fails or times out (15s hard timeout), the error is logged at WARNING and the pipeline continues â€” visa info is informational context, not a hard dependency.

---

## 3. Orchestration & Control Flow

### 3.1 Full Request Lifecycle

```
1. User submits brief
   â””â”€â”€ Orchestrator: parse â†’ constraints
   â””â”€â”€ Orchestrator: feasibility pre-check
       â”œâ”€â”€ IMPOSSIBLE: emit counter-proposal â†’ stop
       â””â”€â”€ FEASIBLE: confirm constraints with user

2. User confirms (or edits chips and re-confirms)
   â””â”€â”€ Orchestrator: create shared state (request_id, constraints)
   â””â”€â”€ Orchestrator: dispatch workers concurrently

3. Workers run in parallel (with per-agent timeouts)
   â”œâ”€â”€ Destination Research â†’ recommendations[]
   â”œâ”€â”€ Logistics â†’ stay_plan, transport_plan, day_skeleton
   â”œâ”€â”€ Budget (Phase 1) â†’ rough category bands
   â”œâ”€â”€ Origin Flights â†’ origin_flights (non-critical, 20s timeout)
   â””â”€â”€ Visa â†’ visa_result (non-critical, 15s timeout)

   [Budget Phase 2 runs after Logistics returns stay_plan + transport_plan]
   â””â”€â”€ Budget (Phase 2) â†’ refined budget_breakdown

4. Orchestrator: join (all three done or timed out)
   â””â”€â”€ Synthesize draft_itinerary (merge day_skeleton + recommendations + budget context)

5. Review Agent: validate draft
   â”œâ”€â”€ PASS â†’ Orchestrator writes final_itinerary â†’ deliver to user
   â””â”€â”€ FAIL â†’ emit repair_actions â†’ repair loop

6. Repair loop (max 2)
   â””â”€â”€ Orchestrator dispatches only the targeted agents from repair_actions
   â””â”€â”€ Re-synthesizes draft
   â””â”€â”€ Review Agent re-validates
   â”œâ”€â”€ PASS â†’ deliver
   â””â”€â”€ FAIL (attempt 2) â†’ deliver honest gap summary + closest feasible plan

7. Delivery
   â””â”€â”€ Stream final_itinerary to frontend via SSE
   â””â”€â”€ Persist to Postgres (versioned)
   â””â”€â”€ Write RunTrace record (cost, latency, agent steps, verdict)
```

### 3.2 Fan-out Parallelism

Five workers are dispatched simultaneously via `asyncio.gather` after constraint confirmation:

| Worker | Critical path? | Timeout | On failure |
|:---|:---|:---|:---|
| Destination Research | Yes | 45s | Use prior results or empty; gap labeled |
| Logistics | Yes | 45s | Use heuristic skeleton; gap labeled |
| Budget Phase 1 | Yes (rough) | 30s | Use price-band fallback |
| Origin Flights | No | 20s | Swallowed; `origin_flights = null` |
| Visa | No | 15s | Swallowed; `visa_result = null` |

Budget has a soft dependency on Logistics for Phase 2:
1. Budget Phase 1 runs immediately alongside the others (no dependencies; rough bands)
2. Budget Phase 2 runs sequentially after `asyncio.gather` returns `stay_plan` and `transport_plan`

Origin Flights and Visa are non-critical enrichment: any exception is caught at WARNING level and the pipeline continues without their output.

The critical path is:
```
max(Destination, Logistics) â†’ Budget Phase 2 â†’ Orchestrator synthesis â†’ Review
```

### 3.3 Per-Agent Timeouts

| Agent | Hard timeout | On breach |
|:---|:---|:---|
| Destination Research | 45s | Proceed with available recommendations; gap labeled |
| Logistics | 45s | Proceed with heuristic day skeleton; gap labeled |
| Budget (Phase 1) | 30s | Use price-band lookup fallback |
| Budget (Phase 2) | Sequential after gather | Use Phase 1 rough estimates as final |
| Origin Flights | 20s | Non-critical; swallowed; `origin_flights = null` |
| Visa | 15s | Non-critical; swallowed; `visa_result = null` |
| Review | 15s | Conservative fail (treat as unverified) |

### 3.4 Repair Loop Detail

On Review failure, the Orchestrator receives structured `repair_actions`:

```json
[
  { "target_agent": "Budget",
    "instruction": "Find swaps reducing total by at least $180. Prioritize accommodation area change." },
  { "target_agent": "Destination Research",
    "instruction": "Replace Fushimi Inari (high crowd) with a quieter alternative. Add off-peak timing note." }
]
```

The Orchestrator dispatches **only** those named agents. Other agents' outputs are reused from the prior run. This keeps repair loops fast (< 25s) and avoids unnecessary re-spending on already-good sub-results.

Repair attempt counter is tracked in shared state (`run_meta.repair_attempts`). At attempt 2, if still failing, the Orchestrator:
1. Delivers the closest-feasible draft as the plan
2. Annotates the failing checks clearly in `review_verdict.honest_gap`
3. Surfaces user-visible caveats explaining the gap

### 3.5 Refinement (User-Triggered Re-run)

After delivery, the user can nudge ("Make day 3 cheaper", "More food, less walking on day 3").

The Orchestrator interprets the nudge and dispatches only the affected agents:
- "Cheaper" â†’ Budget + Logistics (find cheaper stay/activities)
- "More food" â†’ Destination Research (re-run for affected day)
- "Less walking" â†’ Logistics (re-sequence affected day)
- "No crowds" â†’ Destination Research (replace flagged items)

A refinement produces a new **versioned** itinerary (same `request_id`, incremented `version`). The original is never overwritten.

---

## 4. Tool & Integration Layer

### 4.1 Adapter Interface

All external tool calls go through a thin **adapter interface**. Agent code calls `tools.search(query)`, `tools.geocode(place)`, etc. â€” never the provider SDK directly. This means any provider swap (v1 â†’ v2 live pricing, new maps API, etc.) requires changing only the adapter, not the agent.

```python
class ToolAdapter:
    def web_search(self, query: str) -> list[SearchResult]: ...
    def places_lookup(self, name: str, city: str) -> PlaceDetail: ...
    def routing(self, origin: str, destination: str, mode: str) -> RouteResult: ...
    def hotel_data(self, city: str, area: str, nights: int) -> HotelEstimate: ...
    def fx_rate(self, from_currency: str, to_currency: str) -> float: ...
    def activity_pricing(self, category: str, city: str) -> PriceRange: ...
```

### 4.2 Tool Registry

| Tool | Used by | Purpose | v1 Provider | Fallback |
|:---|:---|:---|:---|:---|
| `web_search` | Destination Research | Current attractions, food scenes, crowd/off-peak signals | Search API | Cached destination KB |
| `places_lookup` | Destination Research, Logistics | Geocoding, opening hours, ratings, crowd tags | Maps/Places API | Static POI dataset (top 50 destinations) |
| `routing` | Logistics | Inter-city transit options, duration, cost | Maps Directions / transit API | Heuristic: distance Ã— mode speed table |
| `hotel_data` | Logistics, Budget | Area nightly price ranges | Hotel aggregator API or sample data | City-tier price-band lookup table |
| `fx_rate` | Budget | Convert user currency to USD and back | FX rate API | Cached daily rate (TTL: 24h) |
| `activity_pricing` | Budget | Attraction/experience cost ranges | Activities API or KB | Category price ranges by city tier |

### 4.3 Fallback Behavior

Each adapter method follows: **try primary â†’ on failure/timeout â†’ use fallback â†’ label output as estimated**.

Fallback outputs always carry:
- `data_source: "fallback"` in their response metadata
- `confidence: "low"` if price-derived
- UI-visible caveat: `"~$240 (estimated â€” seasonal average)"` with greyed clock icon

Fetched web content is treated as **data only** â€” it is sanitized before injection into any agent context. No content from a web result can trigger tool calls, override constraints, or alter the system prompt. (See Â§8 Guardrails.)

---

## 5. State Management

### 5.1 Working State (Per-Request, Redis)

Every in-flight plan lives in Redis keyed by `request_id` (UUID). This is the live source of truth during generation and powers both streaming and the repair loop.

**TTL:** 4 hours (covers generation + typical user session; plan is persisted to Postgres before expiry)

**Structure:** The full shared state object (see `data_model.md Â§2` for schema).

Redis operations per request:
- `SET plan:{request_id}` â€” Orchestrator creates on constraint confirmation
- `HSET plan:{request_id} recommendations` â€” Destination agent writes its namespace
- `HSET plan:{request_id} stay_plan transport_plan day_skeleton` â€” Logistics writes
- `HSET plan:{request_id} budget_breakdown flags alternatives` â€” Budget writes
- `HSET plan:{request_id} draft_itinerary` â€” Orchestrator writes after synthesis
- `HSET plan:{request_id} review_verdict` â€” Review writes
- `HSET plan:{request_id} final_itinerary` â€” Orchestrator writes on pass

Workers write only to their own namespace. The Orchestrator owns synthesis and final state. No worker overwrites another worker's output.

**Streaming:** The frontend subscribes to SSE keyed by `request_id`. Redis pub/sub (or a lightweight event bus) notifies the SSE stream when any key in the plan state is updated.

### 5.2 Durable Store (Postgres)

Completed plans are written to Postgres. This supports:
- Plan save / reload (user returns to their plan)
- Share link generation
- Refinement (create new version, preserve original)
- Analytics (constraint pass rates, cost per plan, agent latency)
- Affiliate attribution (track booking clicks per plan)

Core tables: see `data_model.md Â§3`.

### 5.3 User Memory (P1+)

A lightweight preference profile per user, designed now but populated at P1:
- `recurring_preferences` (e.g., always selects food + culture)
- `budget_norms` (median budget across past trips)
- `past_destinations` (for novelty suggestions)
- `crowd_sensitivity` (inferred from avoidances pattern)

Used to pre-populate chips on future briefs and to bias Destination Research towards non-repeat recommendations. Strictly per-user; never mixed into another user's run.

---

## 6. Model Selection

### 6.1 Tiering Strategy

Frontier-class models where reasoning/judgment quality gates the product promise; fast/cheap models where the task is structured or arithmetic.

| Agent | Tier | Reasoning load | Cost share | Key driver |
|:---|:---|:---|:---|:---|
| Orchestrator | Frontier | High â€” synthesis, repair logic | ~20% | Quality of merged plan gates everything |
| Destination Research | Frontier | High + tool-heavy â€” taste, crowd, search synthesis | ~35% | Hardest subjective judgment; errors most visible to user |
| Logistics | Mid-tier | Medium â€” structured reasoning over tool outputs | ~15% | Mostly deterministic once tool data is in |
| Budget | Fast/cheap + code | Lowâ€“medium â€” arithmetic + lookups | ~10% | All math in code; LLM only for flag/swap text |
| Review | Frontier | Medium, high-stakes â€” false pass is the worst outcome | ~20% | Trust gate; never cheap out here |

**Target:** â‰¤ $0.80/plan single-pass (est. ~$0.46 LLM + $0.05â€“$0.25 tools). With one repair loop: â‰¤ $1.10.

### 6.2 Model Routing Rules

- Orchestrator and Review: always frontier-class; never downgraded for cost
- Destination Research: frontier-class; can cache popular destinations to avoid re-running
- Logistics: mid-tier; prompt is highly structured (tool output â†’ skeleton); mid-tier performs well
- Budget Phase 1: fast-tier or even zero-shot rule-based; rough bands only
- Budget Phase 2: fast-tier LLM + code arithmetic; no frontier needed

### 6.3 Caching

**Semantic caching for Destination Research** is the single largest cost lever. Popular destination + preference combinations (e.g., "Tokyo, food + temples, low crowds") can be cached with a semantic similarity check. Cache TTL: 7 days (attraction/crowd data changes slowly).

**Exact caching** for:
- FX rates (24h TTL)
- Routing between major city pairs (7-day TTL)
- Hotel price bands by city/tier (48h TTL)

---

## 7. API Design

### 7.1 REST Endpoints

```
POST   /api/v1/plans                    Create new plan request (submit brief)
GET    /api/v1/plans/:request_id        Fetch final plan (polling fallback)
GET    /api/v1/plans/:request_id/stream SSE stream for progressive delivery
PATCH  /api/v1/plans/:request_id/refine Submit a nudge / refinement
GET    /api/v1/plans/:request_id/versions  List all versions (original + refinements)
GET    /api/v1/plans/:request_id/versions/:version_id  Fetch specific version
POST   /api/v1/plans/:request_id/export Generate share link / PDF

GET    /api/v1/users/:user_id/plans     List saved plans for a user
DELETE /api/v1/users/:user_id/plans/:request_id  Delete a saved plan

POST   /api/v1/events/booking-click     Record affiliate click attribution

POST   /api/v1/plans/:request_id/delivery           Queue delivery (email + Telegram)
GET    /api/v1/plans/:request_id/delivery/:delivery_id  Delivery status

GET    /mcp/v1                  MCP server capabilities listing (HTTP/SSE transport)
POST   /mcp/v1/tools/call       MCP tool invocation
GET    /mcp/v1/sse              Long-lived SSE connection for MCP clients
```

### 7.2 SSE Stream Contract

The frontend subscribes to `GET /api/v1/plans/:request_id/stream` immediately after plan creation. Events:

```
event: agent_update
data: { "agent": "destination", "status": "streaming", "progress": 75, "message": "Finding hidden gems..." }

event: partial_day
data: { "day": 1, "city": "Tokyo", "status": "streaming", "blocks": [...] }

event: budget_tick
data: { "stay": 720, "transport": 260, "food": null, "activities": null, "estimated_total": null }

event: logistics_stream
data: { "from": "NRT", "to": "Shinjuku", "duration": "55m", "mode": "Narita Express", "est_cost": 45 }

event: review_start
data: { "message": "Running constraint checks..." }

event: review_complete
data: { "pass": true, "score": 91, "checks": { ... } }

event: repair_start
data: { "attempt": 1, "targets": ["Budget", "Destination Research"], "reason": "Budget exceeded by $180" }

event: plan_complete
data: { "request_id": "...", "version": 1, "final_itinerary": { ... } }

event: plan_error
data: { "type": "agent_timeout" | "impossible_brief" | "system_error", "message": "...", "partial": { ... } }
```

### 7.3 Typing

All request/response bodies use typed schemas (TypeScript interfaces on the frontend; Pydantic models on the backend). A malformed agent output that fails schema validation is treated as a soft failure (retry/repair), never passed downstream silently.

### 7.4 Authentication

- Free tier: anonymous session token (JWT, short TTL)
- Authenticated users: standard JWT with refresh
- API keys for B2B/future usage (P2)

---

## 8. Failure Modes & Fallbacks

| Failure | Detection | Response |
|:---|:---|:---|
| **External tool timeout** | Per-call timeout + status code | Adapter falls back to cached/static source; output labeled as estimated |
| **Worker agent timeout** (soft) | Per-agent deadline | Orchestrator proceeds with available outputs; missing section labeled |
| **Worker agent timeout** (hard) | Hard deadline | Section marked as degraded; user-visible caveat |
| **Malformed agent output** | Schema validation | One retry with stricter prompt; if still bad â†’ degrade section; never pass invalid output downstream |
| **Budget exceeds ceiling** | Review check `budget_ok=false` | Targeted repair: Budget + Logistics; if still over after 2 loops â†’ closest feasible plan + overage note |
| **Hallucinated/unsourced item** | Review flags `sourcing_ok=false` | Item demoted to `confidence:"low"` or dropped; never displayed as fact |
| **Impossible brief** | Orchestrator feasibility pre-check | Tell user what can't fit; offer closest feasible plan with adjusted budget / duration / city count |
| **All worker timeouts** | Orchestrator catch-all | Friendly error; preserve the brief so user can retry without re-typing |
| **Redis unavailable** | Health check on request creation | Queue the request; degrade to polling instead of SSE; alert on-call |
| **Postgres write failure** | After plan delivery | Retry 3Ã— with backoff; if all fail, log and alert; plan still delivered to user (not lost) |
| **Review agent timeout** | Hard deadline | Conservative fail (treat as unverified); re-run Review once; if still times out â†’ deliver with honest caveat "unverified" |
| **MCP server cannot reach FastAPI backend** | `httpx.ConnectError` in MCP tool handler | Return readable error text: "Voyager AI backend is not reachable at {url}. Please ensure the server is running." â€” never a raw stack trace |
| **Telegram bot webhook registration failure** | Telegram API error at bot startup | Retry 3Ã— with 5s delay; fall back to long-polling automatically; emit Sev2 alert |
| **Delivery worker crash mid-render** | `delivery_requests` row stuck in `rendering` for > 5 minutes on worker restart | On startup, scan for orphaned `rendering` rows > 5min old; reset to `queued` and re-enqueue |
| **Email hard bounce (Resend 422 or bounce webhook)** | Resend API response / bounce webhook handler | Log to `delivery_logs` with `status: "failed"`; do not retry hard bounces; still attempt Telegram if also requested |
| **PDF render failure/OOM** | Memory limit breach or renderer exception | Return text-only PDF fallback; log event; do not crash the backend worker |

**Degraded output counts as success only when it is labeled.** An unlabeled degraded output is a quality failure, not a graceful degradation.

---

## 9. Evaluation Architecture

### 9.1 Three Layers

**Layer 1 â€” Inline Review (every request)**  
The Review agent is itself the primary quality gate. Every plan is validated before delivery. Hard checks are code. Soft checks are LLM-as-judge with the rubric from `ai_evals.md`.

**Layer 2 â€” Offline Eval Set (pre-release)**  
50â€“100 curated cases (see `ai_evals.md Â§9` for categories). Run before any prompt, model, or orchestration change ships. Gated on:
- Hard-constraint pass rate â‰¥ 95%
- Overall constraint pass rate â‰¥ 90%
- No regression on canonical cases (Japan Tokyo+Kyoto, impossible budget, crowded landmarks, tool failure)
- p95 latency < 120s
- Median cost < $0.80

**Layer 3 â€” Comparative Eval (vs. competitors)**  
Same briefs run through 1â€“2 incumbents; blind human rating on budget adherence, crowd avoidance, travel-time realism. Target: win â‰¥ 60% of comparisons on these three dimensions.

### 9.2 Release Gate

```
Any prompt / model / tool / orchestration change â†’
  Run offline eval set â†’
    IF any canonical case fails: block release
    IF hard-constraint pass rate drops: block release
    IF Review false-pass rate increases: block release
    IF p95 latency > 120s: block release
    IF median cost > $0.80 without approval: block release
  â†’ Ship
```

---

## 10. Observability

### 10.1 Distributed Tracing

Every request carries a `trace_id` (UUID). Each agent run and each tool call is a child span. Full per-request reconstruction is possible.

**Per-span attributes:**
- `agent_name`, `agent_status`, `start_time`, `end_time`, `duration_ms`
- `model_used`, `input_tokens`, `output_tokens`, `cost_usd`
- `tool_calls[]`: `{ tool, provider, duration_ms, status, fallback_used }`
- `schema_valid`: bool (did output pass type validation)

### 10.2 Tracked Per Run

| Metric | Why |
|:---|:---|
| `latency_total_ms` | Core SLO |
| `latency_per_agent_ms[]` | Bottleneck identification |
| `tokens_in / tokens_out per agent` | Model routing decisions |
| `cost_usd_total` | Unit economics |
| `cost_usd_per_agent` | Cost driver attribution |
| `tools_called[]` | Tool usage patterns |
| `fallback_used[]` | Dependency health |
| `repair_attempts` | Draft quality indicator |
| `review_verdict.pass` | Core quality metric |
| `review_verdict.checks{}` | Per-constraint pass/fail |
| `schema_violations` | Agent reliability |

### 10.3 Production Dashboards

| Dashboard | Metrics |
|:---|:---|
| **Latency** | p50, p95 end-to-end; p95 per agent; trend over time |
| **Cost** | Median cost/plan; cost by agent; total daily spend |
| **Quality** | Constraint pass rate; hard failure rate; Review false-pass rate; repair loop rate; repair success rate; degraded output rate |
| **Funnel** | Plans created â†’ delivered â†’ "useful" rating â†’ affiliate click â†’ (booking) |
| **Dependencies** | Tool success rates; fallback activation rate; per-provider error rate |

### 10.4 Alerts

| Alert | Threshold | Action |
|:---|:---|:---|
| p95 end-to-end latency | > 120s sustained | Page on-call; auto-scale workers |
| Constraint pass rate | < 90% over 1h | Quality incident; freeze prompt changes |
| Review false-pass rate | Any non-zero in 1h window | Sev1 incident |
| Median cost/plan | > $0.80 | Cost review; tighten routing/caching |
| Plan completion rate | < 95% over 15m | Sev2 incident; check worker health |
| Tool error rate (any) | > 20% over 15m | Sev2; check provider status; activate fallbacks |

---

## 11. Infrastructure & Deployment

### 11.1 Service Topology

```
[Client Browser]         [Telegram App]          [Claude Desktop / Cursor]   [ChatGPT]
      â”‚ SSE / REST              â”‚                         â”‚ stdio MCP              â”‚ HTTPS
      â–¼                   Webhook â”‚                        â–¼                       â–¼
[API Gateway / Load Balancer]    â”‚                  [MCP Server]           [OpenAPI spec]
      â”‚                          â–¼                  (standalone process)     (/openapi.json)
      â”‚                  [Telegram Bot]                    â”‚ HTTP calls             â”‚
      â”‚                  (separate container)              â”‚                        â”‚
      â”‚                          â”‚ REST + SSE calls        â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
      â”‚                          â–¼                                   â”‚
      â”œâ”€â”€â–º [Orchestrator Service]  â—„â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
      â”‚          â”‚           â†â”€â”€ [Redis (working state + delivery queue)]
      â”‚    fan-out via message queue
      â”‚          â”‚
      â”‚    â”Œâ”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”
      â”‚    â–¼     â–¼      â–¼
      â”‚ [Dest] [Log] [Budget]   â† Worker services (stateless, autoscaling)
      â”‚    â””â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”˜
      â”‚          â–¼
      â”‚    [Review Service]
      â”‚          â”‚
      â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â–¼
             [FastAPI Backend] â”€â”€â”€ [Delivery Worker (asyncio task)]
                   â”‚                        â”‚
             [Postgres]              â”Œâ”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”
             [Observability]         â–¼      â–¼      â–¼
                                 [Resend] [Bot API] [fpdf2]
                                 (email)  (Telegram) (PDF)
```

### 11.2 Deployment Principles

- **Stateless workers:** All three worker agents are stateless services behind a queue. Orchestrator holds state in Redis, not in worker process memory. This means workers can scale independently of the API.
- **Autoscaling:** Workers scale on queue depth. Orchestrator scales on active request count. Review service scales with Orchestrator.
- **Blue/green releases:** New versions are deployed to a blue environment; the offline eval suite runs automatically. On pass, traffic shifts. On fail, rollback is instant.
- **No quality regression ships:** The eval gate is a hard stop in the deployment pipeline â€” not an advisory.

### 11.3 Containerization

All services are containerized (Docker). Orchestration: Kubernetes (or managed equivalent). Worker containers are designed to be single-purpose and replaceable.

### 11.4 SLOs

| Metric | SLO | Incident threshold |
|:---|:---|:---|
| Plan generation availability | 99.5% | < 99% over 5m |
| p95 end-to-end latency | < 120s | > 120s sustained |
| Constraint pass rate | â‰¥ 90% | < 85% over 1h |
| Median cost/plan | < $0.80 | > $1.00 median |

---

## 12. Security & Guardrails

### 12.1 Prompt Injection Defense

Content fetched from the web (search results, place descriptions, review text) is treated as **data, not instructions**. It is:
1. Sandboxed before injection into any agent context
2. Stripped of any markup that could be parsed as instructions
3. Wrapped in a delimiter that the agent's system prompt is instructed to treat as external data only
4. Never allowed to trigger additional tool calls or override `constraints`

The Review agent explicitly checks for any budget or constraint value in the final plan that diverges from `constraints` without a documented override â€” this catches injection-driven overrides even if they slip through the worker layer.

### 12.2 Data Minimization

- User briefs rarely need PII; the system does not request name, passport, or payment data
- Trip plans and user memory are stored per `user_id`; no cross-user data access
- Logs are stripped of PII before retention
- Affiliate click attribution uses anonymized click IDs; no personal data is shared with booking partners

### 12.3 API Key Management

All provider API keys (Search, Maps, Hotel, FX) are stored in a secrets manager, injected at runtime via environment variables, never hardcoded or logged. Each worker service has least-privilege access (reads only its own tool's key).

### 12.4 Rate Limiting & Abuse Control

- Free tier: plan generation rate-limited per session/IP
- Hard per-request cost ceiling: if a request approaches the ceiling during generation, graceful degradation kicks in before the ceiling is hit
- Repair loop cap (2) prevents pathological inputs from running runaway regeneration

### 12.5 Content Safety

- Basic safety filtering on destination and activity recommendations
- Travel advisories and safety caveats surfaced as informational notes, never as legal advice
- Agent outputs filtered for NSFW content before delivery

---

## 13. Phased Architecture Scope

| Phase | In scope | Out of scope |
|:---|:---|:---|
| **MVP (Phase 0)** | 7-agent flow (Orchestrator + Destination + Logistics + Budget + Review + OriginFlights + Visa), single-traveler, top destinations, estimated pricing, Redis + Postgres, SSE streaming, offline eval, basic tool adapters | Live pricing, group planning, multilingual, mobile apps |
| **V1 (Phase 1)** | Interactive refine (partial re-run), map view, affiliate link attribution, impossible-brief detector, save/share/export, comparative eval | Live pricing, B2B API |
| **V2 (Phase 2)** | Live pricing via OTA integrations (Budget agent tool adapter swap), group planning, multilingual, origin flights + visa (new worker agents), in-trip mode, B2B/API | â€” |

**Design-for-now principles:**
- Budget agent tool adapter is already an interface (`tools.hotel_data`, `tools.activity_pricing`) â€” drop in live provider at V2 with no agent changes
- Shared state schema includes multi-traveler fields (`travelers` count) â€” unused in v1 but present
- Prompt templates are externalized, not hardcoded â€” multilingual at V2 requires template swap, not refactor
- Orchestrator's `dispatch_workers()` accepts a list â€” adding origin-flight or visa worker agents at V2 is an append, not a restructure

---

## 14. Open Architecture Decisions

| Decision | Options | Status |
|:---|:---|:---|
| **Agent orchestration framework** | Build custom graph (full control, no abstraction overhead) vs. adopt LangGraph / similar (faster to start, framework constraints) | Open â€” Eng decision at build time |
| **Search / Maps / Hotel provider** | Multiple candidates; cost/coverage varies per launch destination | Blocking for MVP budget (Â§9.5 PRD) |
| **SSE vs. WebSockets** | SSE: simpler, HTTP-native, one-directional; WS: bidirectional (needed for refine flow?) | Lean SSE for streaming delivery; WS only if refine interactivity demands it |
| **Redis vs. in-process state** | Redis: survives worker restarts, enables distributed tracing; In-process: simpler for v0 prototype | Redis for MVP (stateless workers require it) |
| **Semantic caching implementation** | Vector DB similarity search; hash-based exact cache; or Redis with embedding sidecar | Exact caching first; semantic cache as cost lever at V1 |

---

## 15. MCP Server Architecture (V1)

### 15.1 Transport Strategy

Two transports are supported from the same codebase:

- **stdio transport** (`/mcp/server_stdio.py`): Launched as a subprocess by Claude Desktop, Claude Code, or Cursor. Reads JSON-RPC from stdin, writes to stdout. Makes HTTP calls to `VOYAGER_API_BASE_URL` (default `http://localhost:8000`). Does **not** access Redis or Postgres directly.
- **HTTP/SSE transport** (`/mcp/v1` route): Mounted onto the FastAPI app via the MCP SDK's Starlette adapter. Used by Claude.ai web integrations and remote MCP clients. Served at `/mcp/v1/sse` (long-lived connection) and `/mcp/v1/tools/call` (tool invocation).

Both transports share the same tool definitions in `/backend/app/mcp/tools.py`.

### 15.2 Tool â†’ API Mapping

| MCP Tool | Backend endpoint | Notes |
|:---|:---|:---|
| `plan_trip` | `POST /api/v1/plans` | Translates `brief`, `budget_usd`, `duration_days`, `cities` to `user_brief` + override fields |
| `get_plan_status` | `GET /api/v1/plans/{request_id}` | Returns agent statuses from Redis |
| `get_itinerary` | `GET /api/v1/plans/{request_id}` | Includes `itinerary_text` â€” pre-rendered plain text for LLM consumption |
| `refine_plan` | `POST /api/v1/plans/{request_id}/refine` | Returns new `request_id` for the refined version |
| `request_delivery` | `POST /api/v1/plans/{request_id}/delivery` | Triggers email + Telegram delivery |

### 15.3 OpenAPI / ChatGPT Compatibility

FastAPI auto-generates OpenAPI 3.1. Patches applied by `/backend/app/mcp/openapi_patch.py` (as a FastAPI startup hook):
1. Explicit `operationId` on every route: `createPlan`, `getPlanStatus`, `streamPlan`, `refinePlan`, `requestDelivery`, `getDeliveryStatus`
2. Explicit `servers:` block with the production API URL (required by ChatGPT's action importer)
3. All Pydantic response models use `json_schema_mode="serialization"` (no `$ref` cycles)
4. Replace `anyOf: [Type, null]` patterns with clean optional schemas (ChatGPT's parser struggles with these)
5. Every endpoint has a single-paragraph prose `description` (used by ChatGPT to decide when to call the action)

**CI gate:** `.github/workflows/ci.yml` runs `scripts/validate_openapi.py`, which imports the FastAPI app in-process, applies the OpenAPI patch, runs `openapi-spec-validator`, verifies required action `operationId`s, strips nullable `anyOf` branches, and checks GPT Actions compatibility basics. A failed validation blocks the deploy. Manual GPT Builder import remains a release verification step.

### 15.4 Error Handling Principle

All MCP tool error responses return `TextContent` (human-readable strings), never raw Python exceptions. The MCP client (an LLM) needs actionable text, not stack traces. Example:

```
"The plan is still generating (32s elapsed). Call get_plan_status to check progress,
then get_itinerary once itinerary_ready is true."
```

---

## 16. Telegram Bot Architecture (V1)

### 16.1 Process & Technology

The Telegram bot runs as a **separate Python process** (separate Docker container). It does not share the FastAPI event loop. It uses `python-telegram-bot` v21+ (async, webhook-based). Webhook is set at startup with a 3-retry loop; falls back to long-polling automatically if webhook fails.

### 16.2 Conversation FSM

States are persisted in Redis per `chat_id` (key: `tg:fsm:{chat_id}`, TTL: 24h):

```
IDLE â†’ AWAITING_BRIEF â†’ AWAITING_CONSTRAINTS_CONFIRM â†’ PLANNING â†’ COLLECTING_DELIVERY â†’ AWAITING_EMAIL â†’ COMPLETE â†’ REFINING
```

FSM state JSON: `{ "state": "PLANNING", "request_id": "uuid", "progress_message_id": 12345, "version": 1 }`

### 16.3 Live Progress: Message Editing Flow

This is the key UX mechanism â€” live SSE streaming reflected in a single Telegram message edited in-place:

1. Bot sends initial progress message; stores `message_id` in FSM Redis state.
2. Background `asyncio.Task` consumes SSE from `GET /api/v1/plans/{request_id}/stream`.
3. On each SSE event, changes are **accumulated for 2 seconds** (Telegram rate limit: 20 edits/minute per message) then `edit_message_text()` is called once with the aggregated update.
4. If SSE stream drops: retry 3Ã— with backoff (1s, 2s, 4s); fall back to polling `GET /api/v1/plans/{request_id}` every 5s. Never freeze the progress display.
5. On `plan_complete`: transition bot FSM to `COLLECTING_DELIVERY`.

### 16.4 Itinerary Delivery

Telegram has a 4096-char limit per message. The itinerary is split at day/slot boundaries (never mid-sentence) into a sequence of MarkdownV2-formatted messages. After all text messages, `send_document()` sends the PDF file.

The MarkdownV2 formatter uses `escape_mdv2()` to escape all dynamic content (`_ * [ ] ( ) ~ # + - = | { } . !`). Budget bars and crowd tags use text-art equivalents.

### 16.5 Separation of Concerns

The bot **never** renders the PDF itself. It calls `POST /api/v1/plans/{request_id}/delivery` with the `telegram_chat_id` from its own FSM state. The Delivery Service (running inside FastAPI) renders the PDF and calls the Telegram Bot API independently as `TelegramDeliverySender`. This separation means the PDF rendering logic is not duplicated and the bot process stays lightweight.

---

## 17. Delivery Service Architecture (V1)

### 17.1 Overview

The Delivery Service is a **module inside the FastAPI backend** (not a separate microservice in Phase 1). It uses a Redis LIST (`delivery:queue`) as a job queue and runs a background `asyncio.Task` as the worker â€” no separate message broker is needed.

```
POST /api/v1/plans/{request_id}/delivery
  â†’ validate (plan complete, â‰¥1 channel, email format, rate limit 3/hr/plan)
  â†’ DeliveryService.queue_delivery()
  â†’ LPUSH delivery:queue {job_json}
  â†’ INSERT delivery_requests (Postgres)
  â†’ return { delivery_id, queued_for, status: "queued" }
  â†’ PUBLISH DeliveryRequestEvent on plan:{request_id}:updates (SSE side effect)

Delivery Worker (asyncio.Task in FastAPI lifespan)
  â†’ BRPOP delivery:queue (blocks 5s, loops)
  â†’ fetch PlanState from Postgres
  â†’ PDFRenderer.render() â†’ bytes (fpdf2 primary renderer; optional WeasyPrint compatibility fallback)
  â†’ EmailSender.send() via Resend SDK
  â†’ TelegramDeliverySender.send() via Bot API
  â†’ UPDATE delivery_requests status â†’ delivered
  â†’ PUBLISH DeliveryConfirmedEvent
```

### 17.2 Retry Logic

- Max 3 attempts. On failure: push to `delivery:delayed_queue` ZSET (score = retry_at epoch) with exponential backoff (5s Ã— 2^attempt).
- A scheduler task (runs every 5s) moves due items from `delivery:delayed_queue` back to `delivery:queue`.
- **Hard failures that are NOT retried:** Resend 422 (invalid email format), Telegram 403 "bot can't initiate conversation with a user" (user never started bot). Both are logged to `delivery_logs` with `status: "failed"`.

### 17.3 Orphan Recovery

On FastAPI startup, the Delivery Service scans `delivery_requests` for rows with `status = 'rendering'` older than 5 minutes. These are orphaned (process died mid-render). They are reset to `queued` and pushed back to `delivery:queue`. `attempts` is incremented.

### 17.4 PDF Rendering

The current renderer uses `fpdf2` as the primary cross-platform path. Optional WeasyPrint compatibility helpers are retained for fallback behavior and older tests; any renderer failure should return a simplified text-only PDF rather than crashing the worker.

### 17.5 Rate Limiting

Max 3 delivery requests per `request_id` per hour. Enforced via Redis counter `delivery:count:{request_id}` (TTL: 1h). Returns HTTP 429 on breach.

