# PRD â€” AI Travel Planner (Multi-Agent System)

| Field | Value |
|---|---|
| **Product** | AI Travel Planner â€” a multi-agent system that turns a one-line travel brief into a constraint-respecting, day-by-day itinerary |
| **Doc type** | Product Requirements Document (tech + business + operations) |
| **Version** | 1.0 (Draft for review) |
| **Status** | Proposed â€” pending eng/design/legal sign-off |
| **Owner** | Product (AI PM) |
| **Last updated** | June 16, 2026 |
| **Reviewers** | Engineering, Design, Data, Legal, Finance |
| **Source** | Internal problem statement â€” "Automations & Multi-Agent Systems" |

---

## 0. TL;DR

We are building an **AI Travel Planner**: a user types a short natural-language brief (*"Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. Love food and temples, hate crowds."*) and the system returns a complete, **trustworthy** day-by-day itinerary that actually respects the budget, avoids crowds where possible, and is geographically realistic.

## Current Product/Code Status

**Last reconciled with code:** 2026-06-20 PT / 2026-06-21 UTC

This PRD remains the product-intent document, not the implementation tracker. The current repo has implemented the core web planning loop and several features originally described as V1/V2 scope:

- Implemented and locally verified: generation, streaming, review/repair, itinerary display, map, PDF, share, saved plans, refinement entry points, and affiliate click tracking.
- Present as code paths but still needing production/channel verification: email delivery, Telegram delivery/bot, MCP client usage, group collaboration, multilingual output, origin flights, visa checks, in-trip mode, B2B API keys, and OTA/live-provider integrations.
- The original v1 non-goals below should now be read as launch-scope decisions, not as "no code exists." Several non-goal areas have prototype or early implementation surfaces and still need business, legal, provider, and operational readiness before launch.

The work is decomposed across **five specialized agents** â€” an **Orchestrator**, and four workers (**Destination Research**, **Logistics**, **Budget**) that run in parallel, followed by a **Review** agent that validates the plan against the original brief before it reaches the user.

**Why now / why this:** The online travel market is large and AI-native planning is the fastest-growing slice of it (global online travel â‰ˆ **USD 685B in 2026**, growing ~10% CAGR per Coherent/IMARC 2026). But the current crop of AI planners share a consistent, documented weakness â€” they *ignore stated budget filters, recommend crowded "tourist-trap" spots, and lose coherence on multi-day / multi-city trips* (per 2026 head-to-head reviews of Mindtrip, Layla, Wanderlog, Gemini). **Constraint satisfaction is our wedge.** We are not the prettiest mood-board; we are the planner you can trust to stay inside the lines.

**The bet in one line:** a *verification-first multi-agent architecture* produces measurably more trustworthy itineraries than a single monolithic prompt, and trust is the unmet need in this category.

---

## 1. Background & Problem Statement

### 1.1 The user problem
Planning a multi-city trip is deceptively hard. A traveler has to research destinations, compare accommodation and inter-city transport, keep a running budget, sequence days to avoid backtracking, and personalize all of it to taste (food, temples) and aversions (crowds). Today this means hours across blogs, maps, OTA sites, and a spreadsheet â€” and the output is still fragile.

A single LLM prompt *looks* like it solves this, but it fails in predictable ways: it hallucinates prices, blows the budget, recommends the single most crowded landmark in the city, and produces day plans that require crossing the city four times. These are exactly the failures users report against today's leading tools.

### 1.2 Who experiences it, and how often
Leisure travelers planning trips that are **multi-day (3+ days), often multi-city, with a real budget ceiling and specific tastes.** This is a recurring, high-stakes, low-frequency task (most people plan a handful of trips per year, but each one carries money and limited vacation time, so the cost of a bad plan is high). The 32â€“43 age band is the largest online-travel cohort (~35% share, IMARC 2026) and skews toward exactly this kind of structured, budget-aware, experience-led planning.

### 1.3 Evidence the problem is unsolved (2026 competitive signal)
From independent 2026 reviews of the category:

- **Budget filters are not respected.** Reviewers note hotel filters that return results outside the set price range â€” a direct failure of the core promise.
- **Crowd-blindness.** A leading planner suggested one of the most-visited mountains in the world for a "quiet" day â€” the opposite of the stated preference.
- **Coherence decays on long/multi-city itineraries.** Depth "fades" on longer trips; the chat-window format produces a non-editable wall of text rather than a structured plan.
- **Friction walls.** Signup gates and paywalled full itineraries block users before they see value.

### 1.4 Cost of not solving
- **User pain:** wasted hours, budget overruns, vacation days spent in tourist crush.
- **Business risk:** the category is consolidating fast (Mindtrip ~350K monthly US visits; Layla 1.1M+ trips planned). A trust-led entrant that is *demonstrably* more reliable can differentiate before the market hardens. Waiting cedes the "trustworthy planner" position to an incumbent.

---

## 2. Goals & Non-Goals

### 2.1 Goals (measurable outcomes)

| # | Goal | How we'll know it succeeded |
|---|---|---|
| G1 | **Produce constraint-respecting plans, reliably** | â‰¥ 90% of generated itineraries pass all hard constraints (duration, cities, budget ceiling) on the Review agent's automated check |
| G2 | **Beat incumbents on the failures they're known for** | In blind side-by-side eval vs. 2 named competitors, our plans win on "budget adherence," "crowd avoidance," and "travel-time realism" â‰¥ 60% of the time |
| G3 | **Deliver a usable plan fast and cheaply** | p50 end-to-end latency < 60s; fully-loaded compute cost < $0.80 per generated plan |
| G4 | **Earn trust â†’ convert** | â‰¥ 25% of users who generate a plan return within 30 days; â‰¥ 4% freeâ†’paid conversion within 90 days |
| G5 | **Make plans actionable, not just readable** | â‰¥ 35% of plans result in at least one outbound booking/affiliate click |
| G6 | **Extend reach through additional channels** | â‰¥ 15% of completed plans delivered via email or Telegram within 3 months of V1 launch; MCP server used in â‰¥ 100 Claude Desktop / Cursor sessions per month |

> Goals are **outcomes, not outputs.** "Build a budget agent" is not a goal; "90% of plans stay within budget" is.

### 2.2 Non-Goals (explicitly out of scope for v1, with rationale)

| Non-goal | Why out of scope |
|---|---|
| **Being a booking engine of record** (we don't take payment / hold inventory) | Regulatory + operational weight (PCI, supplier contracts, refunds) far exceeds v1 value; we link out to partners instead |
| **Real-time dynamic pricing / fare-lock** | Requires deep GDS/OTA integrations and live inventory; v1 uses estimated price *ranges*, not live quotes |
| **Flights to the destination country** | The brief is intra-destination (Tokyoâ†”Kyoto); origin-country flights are a separate, lower-confidence problem; defer to V2 |
| **Group/collaborative planning & cost-splitting** | Strong feature (Wanderlog/Travelry compete here) but a different product surface; single-traveler first |
| **Native mobile apps** | Web-first to ship and learn faster; Layla's mobile-only is a *limitation* reviewers cite, so web is a wedge not a gap |
| **Multilingual output** | English-first for v1; several incumbents are English-only, so not a competitive disadvantage at launch |
| **Offline / on-trip companion mode** | Planning is the wedge; in-trip re-planning is V2+ |
| **Native Telegram payments / booking through the bot** | Bot is a planning and delivery channel, not a booking engine â€” consistent with the web non-goal on in-app payments |
| **MCP server for non-MCP AI clients natively** | MCP is the standard we're targeting (Claude, Cursor, Zed); ChatGPT is reached via the OpenAPI 3.1 spec, not a native MCP integration |

---

## 3. Target Users & Personas

| Persona | Description | Primary job-to-be-done | What they punish you for |
|---|---|---|---|
| **The Constrained Optimizer** (primary) | 28â€“45, plans 2â€“4 trips/yr, real budget ceiling, strong tastes | "Give me a plan I can *trust* that fits my money and my taste" | Blowing the budget; generic tourist-trap suggestions |
| **The Time-Poor Professional** | Busy, decides fast, low tolerance for tab-switching | "Compress research into a confident decision in minutes" | Walls of text; making them do the synthesis |
| **The Experience-Seeker** | Prioritizes food/culture/off-beat over checklist landmarks | "Surface the *good* stuff, not the obvious stuff" | Crowd-heavy, obvious itineraries |
| **The Skeptic** | Burned by AI hallucinations before | "Show me *why* I should believe this plan" | Confident-but-wrong claims with no sourcing |

**Anti-persona (not optimizing for in v1):** large groups coordinating logistics, and pure "browsing for vibes" inspiration users (well served by Mindtrip/Layla).

---

## 4. User Stories

Grouped by persona, ordered by priority. Format: *As a [user], I want [capability] so that [benefit].*

**Constrained Optimizer**
1. As a budget-conscious traveler, I want the plan to stay at or under my stated budget so that I don't have to redo the math myself.
2. As a budget-conscious traveler, I want to see the spend broken into stay / transport / food / activities so that I can see where my money goes and trade off.
3. As a budget-conscious traveler, I want to be warned (with a cheaper alternative) when a choice pushes me over budget so that I stay in control.

**Time-Poor Professional**
4. As a busy traveler, I want a complete day-by-day itinerary from one short prompt so that I don't open ten tabs.
5. As a busy traveler, I want the plan to appear progressively (skeleton first) so that I'm not staring at a spinner.

**Experience-Seeker**
6. As a food-and-culture traveler, I want recommendations matched to "food + temples, hate crowds" so that the plan reflects *my* taste, not a generic top-10.
7. As a crowd-averse traveler, I want less-crowded alternatives and off-peak timing so that I avoid the crush.

**Skeptic**
8. As a skeptical user, I want to see *why* an item was chosen and a confidence/sourcing signal so that I can trust or override it.

**Edge / error states (all personas)**
9. As a user with an impossible brief (e.g., 5 cities, 3 days, $300), I want the system to tell me what won't fit and propose the closest feasible plan rather than silently produce nonsense.
10. As a user, I want a graceful, still-useful plan even if one data source (e.g., live hotel pricing) is unavailable, so that a backend hiccup doesn't block me.

---

## 5. Product Scope & Requirements

### 5.1 Core user flow
1. **Input** â€” single text box (plus optional structured chips: dates, budget, travelers). No signup wall to *generate* a first plan.
2. **Parse & confirm** â€” Orchestrator extracts constraints and shows them back as editable chips (*Destination: Japan Â· 5 days Â· Tokyo + Kyoto Â· $3,000 Â· likes: food, temples Â· avoid: crowds*). One-tap correct.
3. **Generate** â€” fan-out to worker agents; UI streams a day-by-day skeleton that fills in.
4. **Review pass** â€” itinerary is validated; if it fails a hard constraint, it's auto-repaired before display.
5. **Deliver** â€” structured, editable itinerary with budget breakdown, map, per-item rationale + sourcing, and outbound booking links.
6. **Refine** â€” user can nudge ("more food, less walking on day 3"; "cheaper hotels"), which re-runs only the affected agents.

### 5.2 Requirements (MoSCoW / P0â€“P2)

**P0 â€” Must-have (the product is not viable without these)**

| ID | Requirement | Acceptance criteria |
|---|---|---|
| R1 | Parse a free-text brief into structured constraints (destination, duration, cities, budget, preferences, avoidances) | Given a brief, when parsed, then all six constraint fields are populated (or explicitly null) and shown back to the user for confirmation |
| R2 | Orchestrate the 5-agent flow: Orchestrator â†’ [Destination, Logistics, Budget in parallel] â†’ Review | Given confirmed constraints, when generation runs, then the three workers execute concurrently and Review runs after all three return |
| R3 | Produce a day-by-day itinerary covering the full duration and all named cities | Given "5 days, Tokyo + Kyoto," then the plan has 5 distinct days and visits both cities |
| R4 | Stay within the stated budget; show a category breakdown | Given a $3,000 budget, then estimated total â‰¤ $3,000 and a stay/transport/food/activities breakdown is shown; if a draft exceeds budget, Budget agent flags + proposes a cheaper swap before display |
| R5 | Personalize to preferences and de-prioritize crowded options | Given "food + temples, hate crowds," then â‰¥ 70% of activity slots map to a stated preference and known high-crowd landmarks are flagged or replaced with quieter alternatives |
| R6 | Inter-city logistics with realistic travel time | Given Tokyoâ†’Kyoto, then a transport method (e.g., Shinkansen) with duration + cost is included and day plans minimize backtracking |
| R7 | Review-agent validation gate | Before display, the plan is auto-checked against R3â€“R6; failures trigger a bounded repair loop (max 2 retries) and any unresolved gap is surfaced honestly to the user |
| R8 | Graceful degradation | Given a worker agent or external tool failure, then the system returns a partial-but-coherent plan with a labeled gap rather than an error page |
| R9 | Per-item rationale + sourcing | Each major recommendation shows a one-line "why" and a source signal (search result / known data) |

**P1 â€” Should-have (fast-follow)**

| ID | Requirement | Notes |
|---|---|---|
| R10 | Interactive refine (re-run only affected agents on a nudge) | Big UX win; needs partial-state re-execution |
| R11 | Map view of the itinerary | Incumbents win/lose on this; table-stakes for credibility |
| R12 | Outbound booking/affiliate links (hotels, activities) | Primary monetization path |
| R13 | "Impossible brief" detector with closest-feasible counter-proposal | Differentiator vs. tools that silently hallucinate |
| R14 | Save / share / export itinerary (link, PDF) | Reduces the "copy to a doc" friction reviewers cite |

**P1 â€” Should-have (V1 additions â€” MCP, Telegram, Delivery)**

| ID | Requirement | Acceptance criteria |
|---|---|---|
| R20 | MCP server exposing trip planning as tools for Claude Desktop, Claude Code, and Cursor | Given a `claude_desktop_config.json` pointing to the MCP server, when `plan_trip` is called, then a valid `request_id` is returned; `get_itinerary` eventually returns a complete plan. All 5 tools (`plan_trip`, `get_plan_status`, `get_itinerary`, `refine_plan`, `request_delivery`) must be callable without errors |
| R21 | OpenAPI 3.1 spec compatible with ChatGPT Custom GPT Actions at `/openapi.json` | Given the spec at `/openapi.json`, when imported into ChatGPT's GPT builder, then all 5 actions are importable and callable without manual schema fixes. CI gate blocks deploy if import test fails |
| R22 | Telegram Bot with full feature parity including live in-place progress editing | Given a user chatting with the bot, when they send a brief, then a progress message is sent and edited in-place as each agent completes (matching the web streaming view); formatted itinerary is delivered as a message sequence + PDF document |
| R23 | Plan delivery via email (HTML + PDF) and/or Telegram after plan completion | Given a completed plan and a user-provided email address, when delivery is requested, then a rich HTML email with PDF attachment arrives within 60 seconds; given a Telegram chat ID, then the bot delivers the formatted itinerary as messages + PDF |

**P2 â€” Future considerations (design for, don't build yet)**

| ID | Requirement | Why design-for-now |
|---|---|---|
| R15 | Live pricing / fare-lock via OTA integrations | Architect the Budget agent's price source as a swappable interface so live data drops in later |
| R16 | Group / collaborative planning | Keep itinerary data model multi-user-friendly |
| R17 | Multilingual | Keep prompts/templates externalized, not hardcoded |
| R18 | Origin-country flights + visa/entry guidance | Plug-in additional worker agents into the same orchestration contract |
| R19 | In-trip companion / re-planning | Persist plans in a form re-openable on mobile |

---

## 6. System Architecture (Technical)

### 6.1 Overview
A **supervisor/worker (orchestrator) pattern** with a **parallel fan-out** of independent workers and a **terminal verification gate**. This mirrors the problem statement exactly and is chosen deliberately: the four workers operate on *largely independent sub-problems* (what to do, where to stay/how to move, what it costs), so parallelism cuts latency, and the Review gate is what converts "an LLM answer" into "a plan you can trust."

```
                         â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
   user brief â”€â”€â”€â”€â”€â”€â”€â”€â”€â–º â”‚   ORCHESTRATOR      â”‚
                         â”‚  â€¢ parse constraints â”‚
                         â”‚  â€¢ build shared stateâ”‚
                         â”‚  â€¢ delegate          â”‚
                         â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                    â”‚  fan-out (parallel)
              â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
              â–¼                     â–¼                     â–¼
     â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”   â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”   â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
     â”‚  DESTINATION   â”‚   â”‚   LOGISTICS    â”‚   â”‚     BUDGET      â”‚
     â”‚   RESEARCH     â”‚   â”‚  stay / move / â”‚   â”‚  cost estimate  â”‚
     â”‚  what + where  â”‚   â”‚  sequence days â”‚   â”‚  + alternatives â”‚
     â””â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”˜   â””â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”˜   â””â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”˜
             â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”´â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”˜
                            â–¼  join              â–¼
                    â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
                    â”‚   ORCHESTRATOR (synthesis)     â”‚
                    â”‚   merge â†’ draft itinerary      â”‚
                    â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                    â–¼
                          â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
                          â”‚     REVIEW       â”‚  validates vs. brief
                          â”‚  pass / repair   â”‚â—„â”€â”€ repair loop (â‰¤2)
                          â””â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                   â–¼
                         final itinerary â†’ user
```

### 6.2 Agent roster & responsibilities

| Agent | Type | Core responsibility | Reads | Writes |
|---|---|---|---|---|
| **Orchestrator** | Supervisor | Parse brief â†’ constraints; create shared plan state; delegate; synthesize draft; run repair loop | user brief, worker outputs, review verdict | `constraints`, `draft_itinerary`, `final_itinerary` |
| **Destination Research** | Worker | Recommend neighborhoods, temples, food, experiences matched to taste; flag/avoid crowds; tag must-do vs. nice-to-have | `constraints`, web search, reviews | `recommendations[]` (with crowd + preference tags) |
| **Logistics** | Worker | Where to stay per city, inter-city transport, day sequencing to minimize backtracking, travel-time estimates | `constraints`, maps/transit, hotel data | `stay_plan`, `transport_plan`, `day_skeleton` |
| **Budget** | Worker | Estimate per-category cost, convert currency, flag overages, propose cheaper swaps | `constraints`, price ranges, FX | `budget_breakdown`, `flags[]`, `alternatives[]` |
| **Review** | Verifier | Validate draft against every hard + soft constraint; emit pass/fail + structured repair instructions | `constraints`, `draft_itinerary` | `review_verdict` (checklist + repair actions) |

### 6.3 Agent contracts (shared state & I/O schemas)
A single, versioned **shared state object** is the contract between agents. Each agent reads the fields it needs and writes only its namespace â€” this keeps agents independently testable and swappable.

```jsonc
// Shared plan state (abridged)
{
  "request_id": "uuid",
  "constraints": {
    "destination": "Japan",
    "duration_days": 5,
    "cities": ["Tokyo", "Kyoto"],
    "budget": { "amount": 3000, "currency": "USD" },
    "preferences": ["food", "temples"],
    "avoidances": ["crowds"],
    "travelers": 1,
    "dates": null
  },
  "recommendations": [
    { "city": "Kyoto", "type": "temple", "name": "...",
      "preference_match": ["temples"], "crowd_level": "low",
      "priority": "must_do", "rationale": "...", "source": "web:..." }
  ],
  "stay_plan": [
    { "city": "Tokyo", "nights": 2, "area": "...", "est_cost_per_night": 120 }
  ],
  "transport_plan": [
    { "from": "Tokyo", "to": "Kyoto", "mode": "shinkansen",
      "duration_min": 140, "est_cost": 95 }
  ],
  "budget_breakdown": {
    "stay": 720, "transport": 260, "food": 600, "activities": 450,
    "buffer": 220, "estimated_total": 2650, "currency": "USD",
    "flags": [{ "issue": "central Tokyo hotel high", "suggestion": "shift to Asakusa", "delta": -180 }]
  },
  "draft_itinerary": { "days": [ { "day": 1, "city": "Tokyo", "blocks": [ /* ... */ ] } ] },
  "review_verdict": {
    "pass": true,
    "checks": { "duration_ok": true, "cities_ok": true, "budget_ok": true,
                "preferences_ok": true, "crowd_ok": true, "traveltime_ok": true },
    "repairs": []
  },
  "final_itinerary": { /* same shape as draft, post-repair */ },
  "run_meta": { "schema_version": "1.0", "trace_id": "...", "cost_usd": 0.62 }
}
```

Design principles for the contract:
- **Typed and validated.** Every agent output is schema-validated; a malformed output is treated as a soft failure (retry/repair), never silently passed downstream.
- **Append-only per namespace.** Workers don't overwrite each other; the Orchestrator owns synthesis and the Review agent owns the verdict.
- **Source-tagged.** Every recommendation carries provenance so the UI can show sourcing and the Review agent can reason about confidence.

### 6.4 Orchestration & control flow
- **Fan-out:** Destination, Logistics, Budget are dispatched concurrently after constraint confirmation. (Budget has a soft dependency â€” it needs *price-able items* â€” so it runs in two phases: rough category bands immediately, refined totals once Logistics/Destination return.)
- **Join + synthesize:** Orchestrator waits for all three (with per-agent timeouts), then composes the `draft_itinerary`.
- **Review gate + bounded repair:** Review emits a structured verdict. On failure, the Orchestrator dispatches *targeted* repair (e.g., budget fail â†’ re-run Budget + ask Logistics for a cheaper stay), not a full restart. **Max 2 repair loops**, then surface remaining gaps honestly.
- **Determinism controls:** low temperature for the Orchestrator/Review (consistency), slightly higher for Destination (creative breadth). All tool-using steps are idempotent and logged.

### 6.5 State & memory
- **Per-request (working) state:** the shared object above, held in a fast store (e.g., Redis) keyed by `request_id`; this is the source of truth for the run and powers streaming + refine.
- **Durable store:** completed plans persisted (Postgres) for reload, share, refine, and analytics.
- **User memory (P1+):** lightweight preference profile (recurring tastes, budget norms, past destinations) to personalize future briefs â€” designed in now (schema), populated later.
- **No cross-user leakage:** memory is strictly per-user and never mixed into another user's run.

### 6.6 Tool / integration layer
Workers call tools through a thin **adapter interface** so any provider can be swapped without touching agent logic (critical for the P2 "live pricing" upgrade).

| Tool | Used by | Purpose | v1 provider | Fallback / degradation |
|---|---|---|---|---|
| Web search | Destination | Current attractions, food, crowd/off-peak signal | Search API | Cached curated destination KB |
| Places / POI | Destination, Logistics | Geocoding, opening hours, ratings | Maps/Places API | Static POI dataset for top destinations |
| Routing / transit | Logistics | Travel time, inter-city options | Maps Directions / transit API | Heuristic distanceÃ—mode time estimate |
| Hotel data | Logistics, Budget | Areas + nightly price ranges | Hotel/aggregator API or sample data | Price-band lookup table by city/tier |
| Currency / FX | Budget | Convert to user currency | FX rate API | Cached daily rate |
| Activity pricing | Budget | Attraction/experience cost | Activities API / KB | Category price ranges |

> **Key design choice:** v1 uses *estimated price ranges*, not live quotes (see Non-Goals). Every price field is therefore an estimate with a confidence band, and the UI labels it as such â€” this is honest *and* keeps us out of live-inventory complexity until V2.

### 6.7 Model selection per agent
Tiered routing â€” strong models where reasoning/judgment matters, fast/cheap models for structured extraction. (Specific model choices are an eng decision and should be re-benchmarked at build time; the *strategy* is what matters.)

| Agent | Reasoning load | Model tier | Why | Approx share of per-plan cost |
|---|---|---|---|---|
| Orchestrator | High (synthesis, repair logic) | Frontier-class | Quality of the merged plan gates everything | ~20% |
| Destination Research | High + tool-heavy | Frontier-class | Taste-matching + crowd reasoning + search synthesis is the hardest judgment | ~35% |
| Logistics | Medium, structured | Mid-tier | Mostly structured reasoning over tool outputs | ~15% |
| Budget | Lowâ€“medium, arithmetic | Fast/cheap-tier | Deterministic math + lookups; cheap model + code for the arithmetic | ~10% |
| Review | Medium, high-stakes | Frontier-class | The trust gate â€” false "pass" is the worst failure, so don't cheap out here | ~20% |

> **Tradeoff stated honestly:** running three frontier-class agents per plan is the main cost driver. The biggest levers are (a) routing Budget/Logistics to cheaper models, (b) aggressive caching of destination research, and (c) keeping the Review prompt tight. We accept higher cost on Review deliberately â€” a wrong "pass" destroys the product's core promise.

### 6.8 Data model (durable)
Core entities: `User`, `TripRequest` (the brief + constraints), `Itinerary` (versioned, day â†’ blocks), `Recommendation`, `BudgetBreakdown`, `BookingClick` (for affiliate attribution), `RunTrace` (cost/latency/agent steps). Itineraries are versioned so "refine" produces a new version without losing the original.

### 6.9 Failure modes & fallbacks

| Failure | Detection | Handling |
|---|---|---|
| External tool timeout/error | Per-call timeout + status code | Adapter falls back to cached/static source; gap labeled in output |
| Worker agent timeout | Per-agent deadline (e.g., 40s) | Orchestrator proceeds with available outputs; missing section flagged |
| Malformed agent output | Schema validation fails | One retry with a stricter prompt; if still bad â†’ degrade that section |
| Budget over ceiling | Review check `budget_ok=false` | Targeted repair (cheaper stay/activities); if still over after 2 loops â†’ present closest-feasible plan + explicit overage note |
| Hallucinated/unsourced item | Review flags missing/low-confidence source | Item demoted to "unverified" or dropped; never presented as fact |
| Impossible brief | Orchestrator feasibility check at parse time | Tell the user what can't fit and offer the closest feasible plan (R13) |
| Total run failure | Orchestrator catch-all | Friendly error + preserve the brief so the user can retry without re-typing |

### 6.10 Evaluation & quality
Quality is the product, so it's measured at three layers:

1. **The Review agent (in-line, every request).** A deterministic-where-possible checklist:

   | Check | Method |
   |---|---|
   | Duration matches | Count days == requested |
   | Both cities present | Set membership |
   | Within budget | `estimated_total â‰¤ budget` (code, not LLM) |
   | Preference coverage | â‰¥ threshold of slots tagged to a stated preference |
   | Crowd avoidance attempted | No known high-crowd POI without a flag/alternative |
   | Travel-time realism | Per-day movement under a sane bound; inter-city transport present |

   Hard checks (duration, cities, budget) are computed in code for reliability; soft checks (taste, crowd) use an LLM-as-judge with the rubric.

2. **Offline eval set (pre-release + regression).** A curated suite of ~50â€“100 briefs spanning easy â†’ adversarial (impossible budgets, conflicting prefs, obscure destinations), scored on a **constraint-satisfaction rubric** (0â€“100). Gate releases on no regression vs. baseline.

3. **Comparative eval (vs. competitors).** Same briefs run through 1â€“2 incumbents; blind human rating on budget adherence, crowd avoidance, travel-time realism, and overall usefulness. This directly measures G2.

### 6.11 Guardrails & safety
- **Grounding over invention:** prices, hours, and "is this crowded" claims must trace to a tool result or labeled estimate; ungrounded specifics are demoted, not displayed as fact.
- **Honest uncertainty:** estimates carry confidence/range; the system says "I'm not sure" rather than fabricating.
- **Prompt-injection hygiene:** content fetched from the web is treated as *data, not instructions*; tool/search content can never trigger actions or override constraints.
- **No unsafe recommendations:** basic safety filtering on destinations/activities; surface relevant entry/safety caveats as information (not legal advice).
- **PII minimization:** the brief rarely needs PII; we don't request or store more than necessary.

---

## 7. Tech Stack

| Layer | Choice (indicative) | Rationale |
|---|---|---|
| Orchestration | Agent framework with explicit graph control (supervisor + parallel branches) | Need first-class parallelism, retries, and a verification node |
| LLMs | Tiered (frontier-class for Orchestrator/Destination/Review; fast-tier for Logistics/Budget) | Quality where it matters, cost where it doesn't |
| Working state | Redis | Low-latency shared state + streaming |
| Durable store | Postgres | Versioned itineraries, analytics, attribution |
| Tool adapters | Internal interface over Search / Maps / Hotel / FX / Activities APIs | Swap providers without touching agents |
| API | Typed REST/gRPC + server-sent events for streaming | Progressive UI rendering |
| Frontend | Web app (responsive) | Web-first wedge; editable itinerary + map |
| Observability | Distributed tracing per request + per-agent spans | Cost/latency/quality attribution |
| Infra | Containerized services, autoscaling | Bursty, parallel workloads |

---

## 8. Non-Functional Requirements

| Dimension | Target | Notes |
|---|---|---|
| **Latency â€” first paint** | < 10s to confirmed constraints + day skeleton | Stream; never a blank spinner |
| **Latency â€” p50 end-to-end** | < 60s | Parallel fan-out is the enabler |
| **Latency â€” p95 end-to-end** | < 120s | Includes one repair loop |
| **Cost per plan (fully-loaded compute)** | < $0.80 single-pass; < $1.10 with repair | See Â§9.5 breakdown |
| **Reliability** | 99.5% successful plan generation (incl. degraded-but-useful) | Degraded output counts as success only if labeled |
| **Constraint pass rate** | â‰¥ 90% (G1) | Hard checks must be near-100%; soft checks drive the rest |
| **Scalability** | Handle 10Ã— burst (e.g., FIFA WC / Olympics travel spikes 2026) | Stateless workers + queue + autoscale |
| **Data freshness** | Search/POI data â‰¤ provider freshness; FX â‰¤ 24h | Labeled estimates where stale |

---

## 9. Business Model

### 9.1 Market opportunity
The global **online travel market is â‰ˆ USD 660â€“760B in 2026**, projected toward ~USD 1.4T by 2033â€“2034 at ~7â€“10% CAGR (multiple analysts: Coherent ~$684B/2026, IMARC $622.6B/2025, GMI $761.5B/2026). Asia-Pacific leads (~32% share) and the 32â€“43 cohort is the largest planner segment (~35%). **AI-driven personalization is named as a primary growth engine across every analyst.** 2026 specifically is a high-demand travel year (FIFA World Cup 2026, Milano Cortina Winter Olympics) â€” and event-anchored travel is surging (reports cite ~57% of 2026 travelers planning around events).

We are not trying to capture booking GMV in v1; we monetize the **planning + decision layer** (subscriptions) and the **handoff to booking** (affiliate). Even a thin slice of the planning/decision layer of a ~$700B market is large.

### 9.2 Competitive landscape (2026)

| Competitor | Strength | Documented weakness (our opening) |
|---|---|---|
| **Mindtrip** | Visual discovery, maps, in-app booking, ~350K monthly US visits, award-winning | Hotel filters return out-of-budget results; English-only |
| **Layla** | "AI travel agent" feel, 1.1M+ trips, live pricing/PriceLock, 4.9â˜… | Mobile-only; full itinerary paywalled; recommended crowd-heavy spots in tests |
| **Wanderlog** | Best maps, collaboration, generous free tier (~$40/yr Pro) | Less of a reasoning/constraint engine; more an organizer |
| **Google Gemini** | Best real-time data, Flights/Hotels integration | Output trapped in chat; not editable; depth fades on long trips |
| **ChatGPT** | General capability, huge reach | Built for conversation, not trip management; misses things on first pass; manual booking hookups |
| **Newer entrants** (Stardrift, SearchSpot, Travelry, SmartTrippyâ€¦) | Various niches (decision compression, group, all-in-one hub) | Young; fragmented; no clear trust leader |

**Reading of the field:** there is no incumbent that *owns "the planner you can trust to respect your constraints."* Everyone is fighting on inspiration, visuals, or booking integration. The reliability seam is open.

### 9.3 Differentiation / wedge
1. **Verification-first.** A dedicated Review agent that *enforces* budget, cities, duration, taste, and crowd-avoidance before you ever see the plan â€” directly attacking the #1 documented competitor failure.
2. **Honest budgets.** Category breakdown + over-budget warnings + cheaper swaps, not a price filter that lies.
3. **Crowd-aware by design.** Crowd level is a first-class tag on every recommendation, not an afterthought.
4. **Transparent sourcing.** Per-item "why" + source signal â€” built for the skeptic.
5. **Web-first, editable, no signup wall to try** â€” removing the frictions reviewers complain about.

### 9.4 Pricing & packaging

| Tier | Price (indicative) | Includes | Purpose |
|---|---|---|---|
| **Free** | $0, no signup to generate first plan | Limited plans/month, full constraint engine, affiliate booking links | Top-of-funnel; remove the signup-wall complaint; monetize via affiliate |
| **Pro** | ~$8â€“10/mo or ~$60â€“80/yr | Unlimited plans, refine/iterate, saved profiles, export/share, map | Undercut Layla (~$25/mo); land the recurring planner |
| **(Future) API / B2B** | Usage-based | Embed the planner in OTAs / corporate travel | V2+ distribution play |

> Deliberately priced *below* the premium incumbents â€” our value claim is "trustworthy + low-friction," and aggressive pricing accelerates the trust-and-habit loop we need for retention (G4).

### 9.5 Unit economics (illustrative, single-traveler plan)

| Component | Cost / value | Notes |
|---|---|---|
| LLM compute (all 5 agents, single pass) | ~$0.46 | ~80K input + ~18K output tokens blended across tiers |
| Tool/API calls (search, maps, FX, hotel) | ~$0.05â€“0.25 | Cache-heavy; varies by destination |
| **Fully-loaded COGS per plan** | **~$0.50â€“0.80** | ~$0.70â€“1.10 with one repair loop |
| Pro subscriber revenue | ~$8â€“10 / mo | If ~10 plans/mo â†’ ~$7 COGS â†’ thin direct margin |
| **Affiliate revenue per converting plan** | ~4â€“15% of booking value | The real margin engine; one hotel booking can exceed a month of COGS |

**Honest takeaway:** subscriptions alone are roughly break-even at heavy usage; **affiliate/booking handoff is what makes the model healthy.** This argues for (a) ruthless cost control (caching, model routing) and (b) making the plan *actionable* (G5) so bookings happen. It also means free-tier abuse control matters (rate limits per the NFRs).

### 9.6 Go-to-market (lean)
- **SEO + "honest comparison" content** â€” the category is already won/lost on "best AI travel planner 2026" listicles; we compete there with *demonstrated* constraint-adherence (publish our comparative eval).
- **No-friction free tier** as the wedge against signup-walled incumbents.
- **Event-anchored demand** â€” lean into 2026 World Cup / Olympics / festival travel where constraint-heavy, budget-aware planning is acute.
- **Trust as the brand** â€” "the planner that respects your budget and hates crowds as much as you do."

---

## 10. Operations

### 10.1 Deployment & infrastructure
Containerized, autoscaling services with stateless worker agents behind a queue, so we can absorb bursty demand (event spikes) and scale workers independently of the API. Blue/green or canary releases gated on the offline eval suite (no quality regression ships).

### 10.2 Observability & monitoring
- **Per-request distributed trace** with a span per agent and per tool call â€” every plan is fully reconstructable.
- **Tracked per run:** latency (overall + per agent), token + dollar cost, which tools were called/failed, review verdict, repair loops, and final constraint pass/fail.
- **Dashboards:** real-time latency/cost/error; quality dashboard (constraint pass rate, repair-loop rate, degradation rate); funnel (generate â†’ click â†’ book).
- **Alerting:** p95 latency, cost-per-plan, error rate, and constraint-pass-rate thresholds page on breach.

### 10.3 Cost controls
- **Semantic + exact caching** of destination research (the priciest agent) â€” popular destinations are reused across users.
- **Model routing** (frontier only where it earns its keep).
- **Hard per-request cost ceiling** with graceful degradation if approached.
- **Free-tier rate limits + abuse detection** to protect margins.
- **Repair-loop cap** (2) so pathological inputs can't run away.

### 10.4 SLOs / SLAs

| Metric | SLO | Action on breach |
|---|---|---|
| Plan-generation availability | 99.5% | Incident if sustained |
| p95 end-to-end latency | < 120s | Auto-scale; investigate slow agent |
| Constraint pass rate | â‰¥ 90% | Quality incident; freeze risky changes |
| Cost per plan | < $0.80 (median) | Cost review; tighten routing/caching |

### 10.5 Support & escalation
- In-product feedback on every plan ("was this useful? did the budget hold?") â€” feeds both support triage and the eval set.
- Tiered support: self-serve help â†’ human for Pro. Common issues (budget felt wrong, item closed) route to a triage queue that also flags systematic quality problems.

### 10.6 Incident response
- Severity ladder (Sev1 = generation down / budgets systematically wrong; Sev3 = degraded single tool).
- Runbooks for each external-dependency outage (search/maps/hotel/FX) â†’ flip to fallback source.
- Blameless postmortems; quality incidents (e.g., a prompt change that tanked constraint pass rate) are first-class, not just uptime incidents.

### 10.7 Data privacy, security & compliance
- **Data minimization** â€” collect only what the brief needs; PII is rare and not required to generate.
- **User data control** â€” view/delete saved plans and profile; clear retention policy.
- **Regional compliance** â€” GDPR/CCPA-aligned consent and deletion; affiliate/booking redirects disclosed.
- **Security** â€” secrets management for API keys, least-privilege service access, audit logging on data access.
- **Third-party content handling** â€” fetched web content sandboxed as data (injection-safe, Â§6.11).

---

## 11. Success Metrics

### 11.1 Leading indicators (daysâ€“weeks)

| Metric | Target | Measurement |
|---|---|---|
| Plan completion rate | â‰¥ 95% of starts produce a delivered plan | Funnel analytics |
| Constraint pass rate | â‰¥ 90% | Review-agent verdicts |
| p50 / p95 latency | < 60s / < 120s | Tracing |
| Cost per plan | < $0.80 median | Run traces |
| "Useful" rating | â‰¥ 4.2 / 5 | In-product feedback |
| Booking/affiliate click-through | â‰¥ 35% of plans | Attribution |

### 11.2 Lagging indicators (weeksâ€“months)

| Metric | Target | Measurement |
|---|---|---|
| 30-day return rate | â‰¥ 25% | Cohort retention |
| Freeâ†’paid conversion (90d) | â‰¥ 4% | Billing |
| Comparative win rate vs. incumbents | â‰¥ 60% on budget/crowd/travel-time | Blind human eval |
| Affiliate revenue per active user | Trends up QoQ | Finance |
| Support tickets per 1k plans | Trends down | Support |

---

## 12. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Plans still wrong despite Review (eroding the core promise) | Med | High | Code-based hard checks; offline regression gate; LLM-judge calibrated against human ratings |
| Compute cost makes economics unworkable | Med | High | Caching, model routing, cost ceilings; affiliate revenue as the margin engine |
| Latency too slow â†’ drop-off | Med | Med | Parallel fan-out + streaming + first-paint < 10s |
| Stale/incomplete external data (prices, hours) | High | Med | Labeled estimates + confidence bands; honest uncertainty; fallback sources |
| Incumbent ships a better "trust" feature first | Med | High | Move fast on the verification wedge; publish comparative evals to own the narrative |
| Free-tier abuse erodes margins | Med | Med | Rate limits, abuse detection, cost ceilings |
| Prompt injection via fetched web content | Low | High | Treat web content as data only; no tool/content-triggered actions |
| Affiliate/booking partner dependency | Med | Med | Multiple partners; planner value stands alone even without booking |

---

## 13. Phased Roadmap

| Phase | Scope | Exit criteria |
|---|---|---|
| **MVP (Phase 0)** | 5-agent flow (R1â€“R9), single-traveler, top destinations, estimated pricing, web UI, streaming, basic eval set | â‰¥ 90% constraint pass on eval set; p50 < 60s; cost < $0.80/plan |
| **V1 (Phase 1)** | Refine/iterate (R10), map (R11), affiliate links (R12), impossible-brief detector (R13), save/share/export (R14), MCP server + OpenAPI spec (R20, R21), Telegram bot (R22), plan delivery via email + Telegram (R23), comparative eval published | â‰¥ 4% conversion signal; â‰¥ 60% comparative win on the three wedge dimensions; G6 channel reach met |
| **V2 (Phase 2)** | Live pricing (R15), group planning (R16), multilingual (R17), origin flights + visa (R18), in-trip mode (R19), B2B/API | Live-pricing accuracy within target; B2B pilot signed |

---

## 14. Open Questions

| # | Question | Owner | Blocking? |
|---|---|---|---|
| Q1 | Which search/maps/hotel providers, and at what cost/coverage for our launch destinations? | Eng + Finance | **Blocking** (drives Â§9.5) |
| Q2 | Is "estimated price ranges" trustworthy enough for users to act on, or does the wedge require live pricing sooner? | Product + Research | **Blocking** for V1 scope |
| Q3 | What exact thresholds define "preference coverage" and "crowd avoidance" pass/fail? | Product + Data | Non-blocking (tune via eval) |
| Q4 | Affiliate partners + commission terms + disclosure requirements? | BD + Legal | Non-blocking for MVP, blocking for V1 monetization |
| Q5 | Free-tier limits that balance funnel growth vs. cost/abuse? | Product + Finance | Non-blocking (tune post-launch) |
| Q6 | Build vs. buy on the agent orchestration framework? | Eng | Non-blocking |
| Q7 | Data retention window for saved plans + user profiles? | Legal + Eng | Non-blocking for MVP |
| Q8 | Which email provider (Resend vs. SendGrid vs. AWS SES)? | Eng | Non-blocking for MVP; **blocking for R23 delivery** |
| Q9 | Telegram bot token, webhook URL, and hosting strategy (same container as backend vs. separate)? | Eng | Non-blocking for MVP; **blocking for R22 bot** |
| Q10 | PDF renderer choice: WeasyPrint (Python-native, no browser) vs. Playwright headless (higher fidelity, heavier)? | Eng | Non-blocking for MVP; **blocking for R23 PDF** |

---

## 15. Appendix

### A. Worked example trace â€” *"Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. Love food and temples, hate crowds."*

1. **Orchestrator (parse):** `{duration:5, cities:[Tokyo,Kyoto], budget:$3000, prefs:[food,temples], avoid:[crowds]}` â†’ confirmed with user.
2. **Fan-out:**
   - **Destination Research:** quiet Kyoto temple areas (flag the obvious crowded ones, suggest early-morning or lesser-known alternatives); Tokyo food neighborhoods; off-peak experiences. Tags: `crowd_level`, `preference_match`, `must_do/nice_to_have`.
   - **Logistics:** 2 nights Tokyo, 2 nights Kyoto, 1 flexible day; Shinkansen Tokyoâ†’Kyoto (~140 min, ~$95); day plans sequenced to cut backtracking; stay areas chosen for value + access.
   - **Budget (phase 1 â†’ 2):** category bands â†’ refined totals: stay $720 / transport $260 / food $600 / activities $450 / buffer $220 â†’ **est. total $2,650**. Flag: central Tokyo hotel high â†’ suggest Asakusa (âˆ’$180).
3. **Orchestrator (synthesis):** merge into a 5-day draft.
4. **Review:** duration âœ“, both cities âœ“, $2,650 â‰¤ $3,000 âœ“, food+temples coverage âœ“, crowded landmarks flagged/replaced âœ“, travel-time realistic âœ“ â†’ **PASS**.
5. **Deliver:** editable 5-day itinerary + budget breakdown + map + per-item "why" + booking links.

### B. Glossary
- **Agent:** an LLM-driven component with a defined role, inputs, and outputs.
- **Orchestrator / supervisor pattern:** one agent plans and delegates; workers execute; results are merged.
- **Fan-out / fan-in:** dispatch sub-tasks in parallel, then join their results.
- **Constraint satisfaction:** the plan provably meets the user's stated hard limits (duration, cities, budget) and honors soft preferences.
- **Repair loop:** bounded re-execution of specific agents to fix a failed review check.
- **LLM-as-judge:** using a model, guided by a rubric, to score subjective quality.

### C. Constraint-satisfaction rubric (Review + offline eval)

| Dimension | Type | Pass condition |
|---|---|---|
| Duration | Hard (code) | Day count == requested |
| City coverage | Hard (code) | All named cities present |
| Budget | Hard (code) | Estimated total â‰¤ budget |
| Preference coverage | Soft (judge) | â‰¥ threshold of activity slots match a stated preference |
| Crowd avoidance | Soft (judge) | No known high-crowd POI unflagged / no quieter alternative offered |
| Travel-time realism | Soft (judge + heuristic) | Per-day movement bounded; inter-city transport specified |
| Sequencing | Soft (heuristic) | Minimal backtracking across days |

---

*End of PRD v1.0 â€” draft for review. Indicative cost/latency/pricing figures are planning assumptions to be validated against chosen providers (Q1) and re-benchmarked at build time.*

