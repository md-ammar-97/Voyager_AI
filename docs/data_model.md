# Data Model: AI Travel Planner â€” Voyager AI

**Version:** 1.0  
**Status:** Authoritative schema reference  
**Derived from:** PRD v1.0 Â§6.3/6.8, context.md Â§9, ai_evals.md Â§8/12, architecture.md  
**Scope:** Shared agent state, Postgres durable store, Redis working state, eval schemas, validation rules

---

## Current Schema Status

**Last reconciled with code:** 2026-06-20 PT / 2026-06-21 UTC

- Migrations `001` through `015` are present, covering users, trip requests, itineraries, traces, booking clicks, user memory, delivery, price snapshots, group collaboration, multilingual support, flights/visa, in-trip mode, and B2B API keys.
- The implemented `PlanState` metadata field is `run_meta`. The original `_meta` name was removed because Pydantic treats leading-underscore fields as private attributes.
- `PlanState.status` uses the live lifecycle status, including `complete`, `error`, `impossible_brief`, and generating states. Completion quality is tracked separately through `run_meta.final_status` and persisted itinerary `final_status`, where successful terminal values include `complete`, `complete_with_gap`, and `degraded`.
- Redis is the working-state source during generation. Completed plan reads and cost-split operations can fall back to persisted `itineraries.plan_state` when Redis TTL has expired.
- Delivery state is queued through Redis and persisted through delivery records where configured. PDF bytes are rendered primarily by `fpdf2`; WeasyPrint helper functions are retained only for compatibility/fallback behavior.

---

## 1. Design Principles

1. **Typed and validated.** Every agent output is schema-validated on write. A malformed output is a soft failure (retry/repair) â€” it is never passed downstream silently.
2. **Append-only per namespace.** Workers write only to their own namespace in shared state. The Orchestrator owns synthesis. The Review agent owns the verdict. No worker overwrites another.
3. **Source-tagged.** Every recommendation carries `source` and `confidence` fields so the UI can show provenance and the Review agent can reason about trustworthiness.
4. **Estimate-honest.** Any value derived from estimated data (not live pricing) carries `is_estimate: true`. The UI surfaces this to users.
5. **Versioned.** Itineraries are versioned. Refinements produce a new version; the original is preserved.
6. **Currency-explicit.** Every monetary field includes an explicit `currency` code. Never assume USD.

---

## 2. Shared Agent State (Working State)

The central data contract between all five agents. Lives in Redis during generation; persisted to Postgres on completion.

### 2.1 Top-Level Shape

```typescript
interface PlanState {
  request_id: string;          // UUID â€” primary key for all state and SSE
  version: number;             // 1 for original; increments on each refinement
  user_id: string | null;      // null for anonymous free-tier sessions
  created_at: string;          // ISO 8601
  updated_at: string;          // ISO 8601

  constraints: Constraints;
  recommendations: Recommendation[];
  stay_plan: StaySegment[];
  transport_plan: TransportSegment[];
  day_skeleton: DaySkeleton[];
  budget_breakdown: BudgetBreakdown;
  draft_itinerary: Itinerary | null;
  review_verdict: ReviewVerdict | null;
  final_itinerary: Itinerary | null;

  run_meta: RunMeta;

  // V1 addition â€” delivery tracking (session-only; email/telegram_id stored per plan)
  delivery?: {
    delivery_id: string | null;
    email: string | null;
    telegram_chat_id: string | null;
    status: "queued" | "rendering" | "sending" | "delivered" | "failed" | null;
    requested_at: string | null;   // ISO 8601
    delivered_at: string | null;   // ISO 8601
  };
}
```

---

### 2.2 `Constraints`

Written by the Orchestrator at parse time. Read by all agents. Never mutated after confirmation.

```typescript
interface Constraints {
  destination: string;             // e.g. "Japan"
  duration_days: number;           // e.g. 5
  cities: string[];                // e.g. ["Tokyo", "Kyoto"]
  budget: {
    amount: number;                // e.g. 3000
    currency: string;              // ISO 4217, e.g. "USD"
  };
  preferences: string[];           // e.g. ["food", "temples"]
  avoidances: string[];            // e.g. ["crowds"]
  travelers: number;               // default 1
  dates: {
    start: string | null;          // ISO 8601 date or null if not provided
    end: string | null;
  };
  // Derived at parse time
  feasibility: "feasible" | "infeasible" | "borderline";
  feasibility_note: string | null; // Human-readable if borderline or infeasible
}
```

**Validation rules:**
- `duration_days` must equal `(end - start) + 1` when dates are provided
- `cities` must be non-empty (at least one city)
- `budget.amount` must be positive
- `travelers` must be â‰¥ 1

---

### 2.3 `Recommendation`

Written by Destination Research. One item per POI, food spot, neighborhood, or experience.

```typescript
interface Recommendation {
  id: string;                      // UUID
  city: string;                    // Which city this recommendation belongs to
  type: RecommendationType;
  name: string;
  description: string;             // One or two sentences

  // Constraint matching
  preference_match: string[];      // Which of constraints.preferences this satisfies
  avoidance_conflict: string[];    // Which avoidances this may conflict with (if any)

  // Crowd data
  crowd_level: "low" | "medium" | "high";
  crowd_note: string | null;       // e.g. "Visit before 9am to avoid crowds"
  off_peak_timing: string | null;  // e.g. "Weekday mornings", "Arrive at opening"

  // Planning metadata
  priority: "must_do" | "nice_to_have";
  estimated_duration_min: number;  // How long to budget for this activity
  area: string;                    // Neighborhood or district

  // Cost
  est_cost: number | null;
  est_cost_currency: string;
  is_estimate: boolean;

  // Trust signals
  rationale: string;               // "Why this?" â€” one line linking choice to user constraints
  source: string;                  // URL, API reference, or "destination_kb"
  confidence: "high" | "medium" | "low";
}

type RecommendationType =
  | "temple"
  | "shrine"
  | "food"
  | "restaurant"
  | "market"
  | "neighborhood"
  | "experience"
  | "museum"
  | "park"
  | "accommodation_area"
  | "transport_hub"
  | "viewpoint"
  | "other";
```

---

### 2.4 `StaySegment`

Written by the Logistics agent. One record per city stay.

```typescript
interface StaySegment {
  city: string;
  nights: number;
  area: string;                    // Neighborhood recommendation e.g. "Asakusa"
  area_rationale: string;          // Why this area (access, value, preference match)
  est_cost_per_night: number;
  est_cost_currency: string;
  est_total_stay_cost: number;     // nights Ã— est_cost_per_night
  is_estimate: boolean;
  confidence: "high" | "medium" | "low";
  check_in_day: number;            // 1-indexed day of trip
  check_out_day: number;
}
```

---

### 2.5 `TransportSegment`

Written by the Logistics agent. One record per inter-city or significant intra-city transit leg.

```typescript
interface TransportSegment {
  from: string;                    // City or station name
  to: string;                      // City or station name
  mode: TransportMode;
  duration_min: number;
  est_cost: number;
  est_cost_currency: string;
  is_estimate: boolean;
  booking_note: string | null;     // e.g. "Book in advance; sold out on weekends"
  day: number;                     // Which trip day this transit occurs
  time_of_day: "morning" | "afternoon" | "evening" | "flexible";
}

type TransportMode =
  | "shinkansen"
  | "train"
  | "subway"
  | "bus"
  | "ferry"
  | "taxi"
  | "flight"
  | "walk"
  | "other";
```

---

### 2.6 `DaySkeleton`

Written by the Logistics agent. Defines the structure of each day â€” city, theme, time blocks. Empty of content; Orchestrator fills content from `recommendations` during synthesis.

```typescript
interface DaySkeleton {
  day: number;                     // 1-indexed
  city: string;
  theme: string;                   // e.g. "Arrival, food neighborhood, low-crowd evening"
  day_type: "arrival" | "full" | "transit" | "departure" | "flexible";
  blocks: SkeletonBlock[];
  area_cluster: string | null;     // Primary area for the day (for sequencing)
}

interface SkeletonBlock {
  slot: "morning" | "afternoon" | "evening";
  type: "activity" | "transit" | "rest" | "meal" | "accommodation";
  label: string | null;            // Optional pre-filled label (e.g. "Tokyoâ†’Kyoto transit")
  max_duration_min: number;        // Cap on how much time to budget this slot
  recommendation_id: string | null;// Filled by Orchestrator during synthesis
}
```

---

### 2.7 `BudgetBreakdown`

Written by the Budget agent.

```typescript
interface BudgetBreakdown {
  // Category totals
  stay: number;
  transport: number;
  food: number;
  activities: number;
  buffer: number;                  // Recommended contingency (typically 8â€“10% of subtotal)
  estimated_total: number;         // Sum of all categories including buffer
  currency: string;                // ISO 4217

  // Budget status
  within_budget: boolean;          // estimated_total <= constraints.budget.amount
  overage: number;                 // 0 if within budget; positive = amount over
  budget_ceiling: number;          // Mirror of constraints.budget.amount for reference

  // Confidence
  is_estimate: boolean;            // Always true in v1 (no live pricing)
  confidence: "high" | "medium" | "low";
  fx_rate_used: number | null;     // If currency conversion was applied
  fx_rate_as_of: string | null;    // ISO 8601 timestamp

  // Per-category estimates with metadata
  line_items: BudgetLineItem[];

  // Flags and alternatives
  flags: BudgetFlag[];
  alternatives: BudgetAlternative[];
}

interface BudgetLineItem {
  category: "stay" | "transport" | "food" | "activities" | "buffer";
  label: string;                   // e.g. "Hotel, Asakusa (2 nights)"
  amount: number;
  is_estimate: boolean;
  confidence: "high" | "medium" | "low";
}

interface BudgetFlag {
  category: "stay" | "transport" | "food" | "activities";
  issue: string;                   // e.g. "Central Tokyo hotel cost is high"
  delta: number;                   // How much this exceeds a reasonable band (positive = over)
  severity: "warning" | "critical";
}

interface BudgetAlternative {
  replaces_flag_index: number;     // Index into flags[]
  suggestion: string;              // e.g. "Shift stay area to Asakusa"
  estimated_saving: number;        // e.g. 180
  affects_agent: "Logistics" | "Destination Research";
  repair_instruction: string;      // Machine-readable instruction for the repair loop
}
```

---

### 2.8 `Itinerary` (Draft and Final)

Written by the Orchestrator (from `day_skeleton` + `recommendations`). Both `draft_itinerary` and `final_itinerary` use this shape.

```typescript
interface Itinerary {
  trip_summary: TripSummary;
  days: ItineraryDay[];
}

interface TripSummary {
  destination: string;
  duration_days: number;
  cities: string[];
  budget_ceiling: number;
  budget_currency: string;
  estimated_total: number;
  preference_match_summary: string;  // e.g. "Food and temples dominate 78% of activity slots"
  caveats: string[];                 // e.g. ["Hotel prices are estimates; confirm before booking"]
}

interface ItineraryDay {
  day: number;                     // 1-indexed
  city: string;
  date: string | null;             // ISO 8601 date; null if no dates provided
  theme: string;
  day_type: "arrival" | "full" | "transit" | "departure" | "flexible";
  blocks: ItineraryBlock[];
  day_logistics_note: string | null;  // e.g. "Keep this day light â€” arrival day"
  estimated_day_cost: number;
}

interface ItineraryBlock {
  slot: "morning" | "afternoon" | "evening";
  type: "activity" | "transit" | "rest" | "meal" | "accommodation";
  title: string;
  description: string;
  recommendation_id: string | null;  // Foreign key into recommendations[]
  duration_min: number;
  area: string | null;
  travel_time_to_next_min: number | null;
  est_cost: number | null;
  est_cost_currency: string;
  is_estimate: boolean;

  // Trust signals (from Destination agent)
  rationale: string | null;
  source: string | null;
  confidence: "high" | "medium" | "low" | null;

  // Crowd info
  crowd_level: "low" | "medium" | "high" | null;
  crowd_note: string | null;

  // Booking hooks
  booking_url: string | null;      // Affiliate link (P1)
  booking_note: string | null;
}
```

---

### 2.9 `ReviewVerdict`

Written exclusively by the Review agent.

```typescript
interface ReviewVerdict {
  pass: boolean;
  score: number;                   // 0â€“100 composite (see ai_evals.md Â§4)
  repair_attempt: number;          // 0 = first Review; 1 = after first repair; 2 = after second

  // Hard checks (code-computed)
  checks: {
    duration_ok: boolean;          // len(days) == constraints.duration_days
    cities_ok: boolean;            // all cities present in at least one day
    budget_ok: boolean;            // estimated_total <= budget.amount
    intercity_transport_ok: boolean; // transport between all consecutive cities present
    output_complete: boolean;      // all days have â‰¥ 3 meaningful blocks
  };

  // Soft check scores (LLM-as-judge, 0â€“5 each)
  soft_scores: {
    preference_alignment: SoftScore;
    avoidance_handling: SoftScore;
    travel_time_realism: SoftScore;
    sourcing_and_rationale: SoftScore;
    usability: SoftScore;
  };

  // Failures and repair
  hard_failures: HardFailure[];
  soft_warnings: SoftWarning[];
  repair_actions: RepairAction[];

  // Honest gap (set when repair_cap reached and still failing)
  honest_gap: string | null;       // e.g. "Budget is $3,050 â€” over by $50 after 2 repair attempts"

  // User-visible
  user_visible_caveats: string[];  // Always shown regardless of pass/fail
}

interface SoftScore {
  score: number;                   // 0â€“5
  reason: string;                  // Short explanation for the score
}

interface HardFailure {
  check: keyof ReviewVerdict["checks"];
  expected: string;                // e.g. "estimated_total <= 3000 USD"
  actual: string;                  // e.g. "estimated_total = 3180 USD"
}

interface SoftWarning {
  check: keyof ReviewVerdict["soft_scores"];
  issue: string;
}

interface RepairAction {
  target_agent: "Destination Research" | "Logistics" | "Budget" | "Orchestrator";
  instruction: string;             // Machine-readable repair instruction
  priority: "critical" | "advisory";
}
```

---

### 2.10 `RunMeta`

Appended by the Orchestrator; updated throughout the run.

```typescript
interface RunMeta {
  schema_version: string;          // e.g. "1.0"
  trace_id: string;                // UUID for distributed tracing
  request_id: string;              // Same as top-level; redundant for convenience

  // Timing
  started_at: string;              // ISO 8601
  completed_at: string | null;
  latency_total_ms: number | null;
  latency_per_agent: {
    orchestrator_parse_ms: number;
    destination_ms: number;
    logistics_ms: number;
    budget_ms: number;
    review_ms: number;
    orchestrator_synthesis_ms: number;
  };

  // Cost
  cost_usd_total: number;
  cost_usd_per_agent: {
    orchestrator: number;
    destination: number;
    logistics: number;
    budget: number;
    review: number;
  };
  tokens_per_agent: {
    [agent: string]: { input: number; output: number };
  };

  // Quality
  repair_attempts: number;         // 0 | 1 | 2
  tools_called: ToolCallLog[];
  fallbacks_used: string[];        // Names of tools that fell back to cached/static

  // Status
  final_status:
    | "complete"
    | "complete_with_gap"
    | "degraded"
    | "error"
    | "impossible_brief";
}

interface ToolCallLog {
  tool: string;
  provider: string;
  duration_ms: number;
  status: "success" | "fallback" | "error";
  fallback_used: boolean;
}
```

---

## 3. Postgres Durable Schema

Completed plans and user data are persisted here. All monetary amounts are stored as integers in the smallest currency unit (cents) to avoid floating-point issues.

### 3.1 `users`

```sql
CREATE TABLE users (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email         TEXT UNIQUE,                  -- null for anonymous
  session_token TEXT,                          -- short-lived; for anon sessions
  tier          TEXT NOT NULL DEFAULT 'free', -- 'free' | 'pro'
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

### 3.2 `trip_requests`

One row per plan generation request (including refinements â€” each refinement is a new row with the same `original_request_id`).

```sql
CREATE TABLE trip_requests (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  original_request_id UUID REFERENCES trip_requests(id), -- null for originals; set for refinements
  version             INTEGER NOT NULL DEFAULT 1,
  user_id             UUID REFERENCES users(id),

  -- The brief
  user_brief          TEXT NOT NULL,
  nudge               TEXT,                              -- set on refinements

  -- Parsed constraints (denormalized for query performance)
  destination         TEXT,
  duration_days       INTEGER,
  cities              TEXT[],
  budget_amount       BIGINT,                           -- in smallest currency unit (cents)
  budget_currency     CHAR(3),
  preferences         TEXT[],
  avoidances          TEXT[],
  travelers           INTEGER DEFAULT 1,
  trip_start_date     DATE,
  trip_end_date       DATE,

  -- Status
  status              TEXT NOT NULL DEFAULT 'pending',   -- pending | generating | complete | error | impossible
  feasibility         TEXT,                              -- feasible | infeasible | borderline

  -- Run metadata
  trace_id            UUID,
  repair_attempts     INTEGER DEFAULT 0,
  latency_total_ms    INTEGER,
  cost_usd_cents      INTEGER,                           -- fully-loaded compute cost in cents
  final_status        TEXT,                              -- matches RunMeta.final_status

  created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at        TIMESTAMPTZ
);

CREATE INDEX idx_trip_requests_user_id ON trip_requests(user_id);
CREATE INDEX idx_trip_requests_original ON trip_requests(original_request_id);
CREATE INDEX idx_trip_requests_status ON trip_requests(status);
```

### 3.3 `itineraries`

One row per completed itinerary (each request_id produces one itinerary row).

```sql
CREATE TABLE itineraries (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id      UUID NOT NULL REFERENCES trip_requests(id),
  version         INTEGER NOT NULL DEFAULT 1,

  -- The full plan state as JSONB (source of truth for the complete plan)
  plan_state      JSONB NOT NULL,           -- Full PlanState object

  -- Denormalized for analytics queries
  review_pass     BOOLEAN,
  review_score    INTEGER,
  estimated_total BIGINT,                   -- in cents
  currency        CHAR(3),
  repair_attempts INTEGER DEFAULT 0,
  has_gap         BOOLEAN DEFAULT false,

  -- Share
  share_token     TEXT UNIQUE,              -- null until user shares
  share_expires_at TIMESTAMPTZ,

  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_itineraries_request_id ON itineraries(request_id);
CREATE INDEX idx_itineraries_share_token ON itineraries(share_token) WHERE share_token IS NOT NULL;
```

### 3.4 `run_traces`

Per-run observability record. Written after plan completion regardless of success/failure.

```sql
CREATE TABLE run_traces (
  id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id            UUID NOT NULL REFERENCES trip_requests(id),
  trace_id              UUID NOT NULL,

  -- Agent timing (ms)
  latency_total_ms      INTEGER,
  latency_orchestrator_ms INTEGER,
  latency_destination_ms  INTEGER,
  latency_logistics_ms    INTEGER,
  latency_budget_ms       INTEGER,
  latency_review_ms       INTEGER,

  -- Cost (USD cents)
  cost_total_cents        INTEGER,
  cost_orchestrator_cents INTEGER,
  cost_destination_cents  INTEGER,
  cost_logistics_cents    INTEGER,
  cost_budget_cents       INTEGER,
  cost_review_cents       INTEGER,

  -- Token counts
  tokens_in_total         INTEGER,
  tokens_out_total        INTEGER,

  -- Quality
  repair_attempts         INTEGER DEFAULT 0,
  review_pass             BOOLEAN,
  review_score            INTEGER,
  hard_failures           TEXT[],           -- check names that failed
  fallbacks_used          TEXT[],           -- tool names that fell back

  -- Status
  final_status            TEXT,

  created_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_run_traces_request_id ON run_traces(request_id);
CREATE INDEX idx_run_traces_created_at ON run_traces(created_at);
```

### 3.5 `booking_clicks`

Attribution record for each affiliate/booking outbound click.

```sql
CREATE TABLE booking_clicks (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id      UUID REFERENCES trip_requests(id),
  itinerary_id    UUID REFERENCES itineraries(id),
  user_id         UUID REFERENCES users(id),

  -- What was clicked
  item_type       TEXT,                   -- 'hotel' | 'activity' | 'transport' | 'restaurant'
  item_name       TEXT,
  city            TEXT,
  partner         TEXT,                   -- Affiliate partner name
  booking_url     TEXT,

  -- Attribution
  click_id        UUID DEFAULT gen_random_uuid(),  -- Shared with partner for commission tracking
  session_id      TEXT,

  clicked_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_booking_clicks_request_id ON booking_clicks(request_id);
CREATE INDEX idx_booking_clicks_user_id ON booking_clicks(user_id);
CREATE INDEX idx_booking_clicks_clicked_at ON booking_clicks(clicked_at);
```

### 3.6 `user_memory` (P1+, schema now)

Lightweight per-user preference profile. Populated from completed trips.

```sql
CREATE TABLE user_memory (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id             UUID NOT NULL REFERENCES users(id) UNIQUE,

  -- Inferred from past trips
  recurring_preferences TEXT[],           -- e.g. ["food", "temples", "culture"]
  recurring_avoidances  TEXT[],           -- e.g. ["crowds", "nightlife"]
  median_budget_usd_cents BIGINT,
  past_destinations   TEXT[],             -- e.g. ["Japan", "Italy"]
  crowd_sensitivity   TEXT,               -- 'low' | 'medium' | 'high' (inferred)
  preferred_pace      TEXT,               -- 'relaxed' | 'moderate' | 'packed'

  updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

---

## 4. Redis Working State

### 4.1 Key Structure

```
# Core plan state
plan:{request_id}           â†’ JSON string (full PlanState, or per-namespace fields as HSET)
plan:{request_id}:status    â†’ string (generating | review | repair | complete | error)
plan:{request_id}:agents    â†’ HSET of agent statuses

# Delivery queue (V1)
delivery:queue              â†’ LIST (LPUSH to enqueue, BRPOP to dequeue by worker)
delivery:delayed_queue      â†’ ZSET (score = retry_at epoch; moved to delivery:queue when due)
delivery:{id}:status        â†’ string: queued|rendering|sending|delivered|failed (TTL: 24h)
delivery:{id}:error         â†’ string: error message if failed (TTL: 24h)
delivery:count:{request_id} â†’ integer counter (TTL: 1h; rate-limit: max 3 delivery requests/plan)

# Telegram bot FSM (V1)
tg:fsm:{chat_id}            â†’ JSON FSM state: { state, request_id, progress_message_id, version }
                               TTL: 24h; refreshed on every state transition
tg:sse_task:{request_id}:{chat_id} â†’ "active"|"stopped" (TTL: 2h; marks running SSE consumer tasks)

# MCP session (V1 â€” HTTP/SSE transport only)
mcp:session:{session_id}    â†’ JSON { created_at, tool_call_count } (TTL: 1h)
```

### 4.2 Agent Status Hash

```redis
HSET plan:{request_id}:agents
  orchestrator  "complete"
  destination   "streaming:75:Finding hidden gems..."
  logistics     "active:40:Optimizing rail routes..."
  budget        "active:20:Validating seasonal rates..."
  review        "pending:0:"
```

Format: `{status}:{progress_pct}:{message}`

### 4.3 Pub/Sub for SSE

When any agent writes to its namespace, it publishes to channel `plan:{request_id}:updates`. The SSE handler subscribes to this channel and forwards events to the connected client.

```
PUBLISH plan:{request_id}:updates  '{"event":"agent_update","agent":"destination","status":"streaming","progress":75}'
```

### 4.4 TTLs

| Key pattern | TTL |
|:---|:---|
| `plan:{request_id}` | 4 hours |
| `plan:{request_id}:agents` | 4 hours |
| `plan:{request_id}:updates` | â€” (pub/sub, no TTL) |

Plans are persisted to Postgres before TTL expiry during delivery.

---

## 5. Eval Dataset Schema

Schema for offline evaluation cases (from `ai_evals.md Â§8`). Stored in version-controlled JSON files.

```typescript
interface EvalCase {
  case_id: string;                 // e.g. "JPN_5D_BUDGET_CROWD_001"
  category: EvalCategory;
  user_brief: string;

  expected_constraints: {
    destination: string;
    duration_days: number;
    cities: string[];
    budget: { amount: number; currency: string } | null;
    preferences: string[];
    avoidances: string[];
  };

  hard_assertions: string[];       // Code-evaluable: "itinerary.days.length == 5"
  soft_assertions: string[];       // Judge-evaluable: "food and temples dominate activity choices"

  // Expected outcomes for infeasible / edge cases
  expected_feasibility?: "feasible" | "infeasible" | "borderline";
  expected_counter_proposal?: boolean;   // Should system offer an alternative?
  expected_degraded_output?: boolean;    // Is tool failure simulated?

  judge_notes: string;
  canonical: boolean;              // true = always run; blocks release on failure
  added_at: string;                // ISO 8601
  last_updated: string;
}

type EvalCategory =
  | "happy_path"
  | "missing_fields"
  | "impossible_brief"
  | "tight_budget"
  | "luxury_budget"
  | "multi_city_complexity"
  | "crowd_averse"
  | "conflicting_preferences"
  | "obscure_destination"
  | "tool_failure"
  | "long_trip"
  | "short_trip"
  | "special_constraints"
  | "refinement"
  | "prompt_injection";
```

---

## 6. LLM-as-Judge Input/Output Schema

Used by the Review agent for soft checks, and in offline evals.

### 6.1 Judge Input

```typescript
interface JudgeInput {
  constraints: Constraints;
  itinerary: Itinerary;
  budget_breakdown: BudgetBreakdown;
}
```

### 6.2 Judge Output

```typescript
interface JudgeOutput {
  preference_alignment: SoftScore;
  avoidance_handling: SoftScore;
  travel_time_realism: SoftScore;
  sourcing_and_rationale: SoftScore;
  usability: SoftScore;
  critical_failures: string[];         // Severe issues warranting immediate repair
  repair_recommendations: RepairAction[];
}
```

---

## 7. Validation Rules Reference

### 7.1 Hard Checks (Code)

These must be implemented in code, not LLM judgment. Failure of any hard check â†’ `review_verdict.pass = false`.

| Check | Expression | Error message on fail |
|:---|:---|:---|
| Duration | `itinerary.days.length === constraints.duration_days` | `Duration mismatch: got {actual}, expected {expected}` |
| City coverage | `constraints.cities.every(c => itinerary.days.some(d => d.city === c))` | `City missing from itinerary: {city}` |
| Budget ceiling | `budget_breakdown.estimated_total <= constraints.budget.amount` | `Over budget: {total} > {ceiling} {currency}` |
| Intercity transport | `all city transitions in days have a matching TransportSegment` | `Missing transport between {from} and {to}` |
| Output completeness | `itinerary.days.every(d => d.blocks.length >= 3)` | `Day {n} has fewer than 3 activity blocks` |
| Line item sum | `[stay+transport+food+activities+buffer] === estimated_total` | `Budget line items don't add up: {sum} â‰  {total}` |
| Currency explicit | `all monetary fields have currency set` | `Missing currency on {field}` |

### 7.2 Soft Check Thresholds (LLM-as-judge)

Soft checks fail if their score falls below the floor.

| Check | Pass threshold | Weight in composite score |
|:---|:---|:---|
| Preference alignment | â‰¥ 3 / 5 | 15% |
| Avoidance handling | â‰¥ 3 / 5 | 15% |
| Travel-time realism | â‰¥ 3 / 5 | 15% |
| Sourcing and rationale | â‰¥ 3 / 5 | 10% |
| Usability | â‰¥ 3 / 5 | 5% |

Hard checks contribute binary 0/10 to the composite score.

### 7.3 Composite Score Formula

```
score = (
  (duration_ok ? 10 : 0) +
  (cities_ok ? 10 : 0) +
  (budget_ok ? 20 : 0) +
  (intercity_transport_ok ? 0 : 0) +  // captured in cities/duration
  (output_complete ? 5 : 0) +
  (preference_alignment.score / 5) * 15 +
  (avoidance_handling.score / 5) * 15 +
  (travel_time_realism.score / 5) * 15 +
  (sourcing_and_rationale.score / 5) * 10 +
  (usability.score / 5) * 5
)
// Range: 0â€“100
```

Score bands:

| Score | Interpretation | Action |
|:---|:---|:---|
| 90â€“100 | Excellent | Deliver |
| 80â€“89 | Good | Deliver with minor caveats |
| 70â€“79 | Acceptable | Deliver; surface soft warnings to user |
| 60â€“69 | Weak | Trigger repair if attempt < 2 |
| < 60 | Fail | Trigger repair; if cap reached, deliver with honest gap |

---

## 8. SSE Event Payloads

Typed payloads for all SSE events emitted during generation (consumed by frontend).

```typescript
// Discriminated union over event type
type SSEEvent =
  | AgentUpdateEvent
  | PartialDayEvent
  | BudgetTickEvent
  | LogisticsStreamEvent
  | ReviewStartEvent
  | ReviewCompleteEvent
  | RepairStartEvent
  | PlanCompleteEvent
  | PlanErrorEvent
  | DeliveryRequestEvent    // V1: emitted after plan_complete when delivery endpoint is queued
  | DeliveryConfirmedEvent; // V1: emitted when email/telegram delivery succeeds

interface AgentUpdateEvent {
  event: "agent_update";
  agent: "orchestrator" | "destination" | "logistics" | "budget" | "review";
  status: "pending" | "active" | "streaming" | "complete" | "error";
  progress: number;             // 0â€“100
  message: string;
}

interface PartialDayEvent {
  event: "partial_day";
  day: number;
  city: string;
  status: "skeleton" | "streaming" | "complete";
  blocks: Partial<ItineraryBlock>[];
}

interface BudgetTickEvent {
  event: "budget_tick";
  stay: number | null;
  transport: number | null;
  food: number | null;
  activities: number | null;
  estimated_total: number | null;
  currency: string;
}

interface LogisticsStreamEvent {
  event: "logistics_stream";
  from: string;
  to: string;
  duration_min: number;
  mode: TransportMode;
  est_cost: number | null;
  currency: string;
}

interface ReviewStartEvent {
  event: "review_start";
  message: string;
}

interface ReviewCompleteEvent {
  event: "review_complete";
  pass: boolean;
  score: number;
  checks: ReviewVerdict["checks"];
}

interface RepairStartEvent {
  event: "repair_start";
  attempt: number;              // 1 or 2
  targets: string[];            // Agent names being re-run
  reason: string;
}

interface PlanCompleteEvent {
  event: "plan_complete";
  request_id: string;
  version: number;
  final_itinerary: Itinerary;
  review_verdict: ReviewVerdict;
  budget_breakdown: BudgetBreakdown;
}

interface PlanErrorEvent {
  event: "plan_error";
  type: "agent_timeout" | "impossible_brief" | "system_error" | "repair_cap_exceeded";
  message: string;
  partial: Partial<Itinerary> | null;   // Best available partial plan
  counter_proposals: CounterProposal[] | null;
}

interface CounterProposal {
  label: string;               // e.g. "3 days (within $300)"
  adjusted_constraints: Partial<Constraints>;
  request_cta: string;         // e.g. "SEE PLAN"
}

// V1 additions to the SSEEvent union
interface DeliveryRequestEvent {
  event: "delivery_request";
  delivery_id: string;
  request_id: string;
  channels: Array<"email" | "telegram">;
  status: "queued";
  // Frontend: show persistent delivery CTA banner after plan_complete
}

interface DeliveryConfirmedEvent {
  event: "delivery_confirmed";
  delivery_id: string;
  channels_delivered: Array<"email" | "telegram">;
  delivered_at: string;   // ISO 8601
}
```

---

## 9. Worked Example â€” Full State Object

The canonical Japan Tokyo + Kyoto example (`JPN_5D_BUDGET_CROWD_001`) in its complete post-Review state.

```json
{
  "request_id": "a3f8c2d1-0000-0000-0000-000000000001",
  "version": 1,
  "user_id": null,
  "created_at": "2026-06-16T09:00:00Z",
  "updated_at": "2026-06-16T09:01:02Z",

  "constraints": {
    "destination": "Japan",
    "duration_days": 5,
    "cities": ["Tokyo", "Kyoto"],
    "budget": { "amount": 3000, "currency": "USD" },
    "preferences": ["food", "temples"],
    "avoidances": ["crowds"],
    "travelers": 1,
    "dates": { "start": null, "end": null },
    "feasibility": "feasible",
    "feasibility_note": null
  },

  "recommendations": [
    {
      "id": "rec-001",
      "city": "Kyoto",
      "type": "temple",
      "name": "Fushimi Inari Taisha (Early Morning)",
      "description": "Thousands of vermilion torii gates on a forested mountain. Magical before 7am.",
      "preference_match": ["temples"],
      "avoidance_conflict": ["crowds"],
      "crowd_level": "low",
      "crowd_note": "Visit before 7am to avoid tour groups",
      "off_peak_timing": "Before 7:00am weekdays",
      "priority": "must_do",
      "estimated_duration_min": 90,
      "area": "Fushimi",
      "est_cost": 0,
      "est_cost_currency": "USD",
      "is_estimate": true,
      "rationale": "Top temple preference match; crowd issue resolved with early-morning timing",
      "source": "web:japan-guide.com/fushimi-inari",
      "confidence": "high"
    },
    {
      "id": "rec-002",
      "city": "Tokyo",
      "type": "food",
      "name": "Yanaka Ginza Food Street",
      "description": "Old-town covered shopping street with local yakitori, tofu shops, and street food.",
      "preference_match": ["food"],
      "avoidance_conflict": [],
      "crowd_level": "low",
      "crowd_note": "Local neighbourhood; very few tourists",
      "off_peak_timing": null,
      "priority": "must_do",
      "estimated_duration_min": 120,
      "area": "Yanaka",
      "est_cost": 25,
      "est_cost_currency": "USD",
      "is_estimate": true,
      "rationale": "Food preference + crowd avoidance â€” low-tourist neighbourhood with strong local food scene",
      "source": "web:tokyocheapo.com/yanaka",
      "confidence": "medium"
    }
  ],

  "stay_plan": [
    {
      "city": "Tokyo",
      "nights": 2,
      "area": "Asakusa",
      "area_rationale": "Better value than Shinjuku; walkable to Senso-ji and Yanaka; good metro access",
      "est_cost_per_night": 120,
      "est_cost_currency": "USD",
      "est_total_stay_cost": 240,
      "is_estimate": true,
      "confidence": "medium",
      "check_in_day": 1,
      "check_out_day": 3
    },
    {
      "city": "Kyoto",
      "nights": 3,
      "area": "Higashiyama",
      "area_rationale": "Walking distance to major temples; quieter than Gion central; good ryokan options",
      "est_cost_per_night": 160,
      "est_cost_currency": "USD",
      "est_total_stay_cost": 480,
      "is_estimate": true,
      "confidence": "medium",
      "check_in_day": 3,
      "check_out_day": 6
    }
  ],

  "transport_plan": [
    {
      "from": "Tokyo Station",
      "to": "Kyoto Station",
      "mode": "shinkansen",
      "duration_min": 140,
      "est_cost": 95,
      "est_cost_currency": "USD",
      "is_estimate": true,
      "booking_note": "Reserve seat in advance; Nozomi is fastest but not covered by JR Pass",
      "day": 3,
      "time_of_day": "morning"
    }
  ],

  "budget_breakdown": {
    "stay": 720,
    "transport": 260,
    "food": 600,
    "activities": 450,
    "buffer": 220,
    "estimated_total": 2250,
    "currency": "USD",
    "within_budget": true,
    "overage": 0,
    "budget_ceiling": 3000,
    "is_estimate": true,
    "confidence": "medium",
    "fx_rate_used": null,
    "fx_rate_as_of": null,
    "line_items": [
      { "category": "stay", "label": "Hotel Asakusa (2 nights) + Ryokan Higashiyama (3 nights)", "amount": 720, "is_estimate": true, "confidence": "medium" },
      { "category": "transport", "label": "Shinkansen + local transit (IC card estimate)", "amount": 260, "is_estimate": true, "confidence": "medium" },
      { "category": "food", "label": "Meals Ã— 5 days ($120/day avg.)", "amount": 600, "is_estimate": true, "confidence": "medium" },
      { "category": "activities", "label": "Temple entries + experiences", "amount": 450, "is_estimate": true, "confidence": "low" },
      { "category": "buffer", "label": "Contingency (10%)", "amount": 220, "is_estimate": true, "confidence": "high" }
    ],
    "flags": [],
    "alternatives": []
  },

  "review_verdict": {
    "pass": true,
    "score": 91,
    "repair_attempt": 0,
    "checks": {
      "duration_ok": true,
      "cities_ok": true,
      "budget_ok": true,
      "intercity_transport_ok": true,
      "output_complete": true
    },
    "soft_scores": {
      "preference_alignment": { "score": 5, "reason": "Food and temples dominate all activity slots" },
      "avoidance_handling":   { "score": 4, "reason": "High-crowd spots resolved with off-peak timing; one minor gap on Day 2 afternoon" },
      "travel_time_realism":  { "score": 5, "reason": "Days cluster by area; no backtracking; transit days are appropriately light" },
      "sourcing_and_rationale": { "score": 4, "reason": "Most items sourced; two activity prices estimated from category averages" },
      "usability":            { "score": 5, "reason": "Morning/afternoon/evening clearly structured; costs visible" }
    },
    "hard_failures": [],
    "soft_warnings": [
      { "check": "avoidance_handling", "issue": "Day 2 afternoon includes Senso-ji without explicit off-peak note" }
    ],
    "repair_actions": [],
    "honest_gap": null,
    "user_visible_caveats": [
      "All prices are estimates; confirm hotel and Shinkansen rates before booking.",
      "Activity costs can vary by season â€” budget a 15% buffer for peak periods."
    ]
  },

  "run_meta": {
    "schema_version": "1.0",
    "trace_id": "t-0000-0001",
    "request_id": "a3f8c2d1-0000-0000-0000-000000000001",
    "started_at": "2026-06-16T09:00:00Z",
    "completed_at": "2026-06-16T09:01:02Z",
    "latency_total_ms": 62000,
    "latency_per_agent": {
      "orchestrator_parse_ms": 3200,
      "destination_ms": 31000,
      "logistics_ms": 22000,
      "budget_ms": 18000,
      "review_ms": 12000,
      "orchestrator_synthesis_ms": 6000
    },
    "cost_usd_total": 0.64,
    "cost_usd_per_agent": {
      "orchestrator": 0.13,
      "destination": 0.22,
      "logistics": 0.09,
      "budget": 0.07,
      "review": 0.13
    },
    "tokens_per_agent": {
      "orchestrator": { "input": 8000, "output": 2000 },
      "destination":  { "input": 22000, "output": 6000 },
      "logistics":    { "input": 12000, "output": 3000 },
      "budget":       { "input": 9000, "output": 2000 },
      "review":       { "input": 18000, "output": 4000 }
    },
    "repair_attempts": 0,
    "tools_called": [
      { "tool": "web_search", "provider": "search_api", "duration_ms": 1200, "status": "success", "fallback_used": false },
      { "tool": "places_lookup", "provider": "maps_api", "duration_ms": 800, "status": "success", "fallback_used": false },
      { "tool": "routing", "provider": "maps_api", "duration_ms": 600, "status": "success", "fallback_used": false },
      { "tool": "hotel_data", "provider": "hotel_api", "duration_ms": 950, "status": "fallback", "fallback_used": true },
      { "tool": "fx_rate", "provider": "fx_api", "duration_ms": 120, "status": "success", "fallback_used": false }
    ],
    "fallbacks_used": ["hotel_data"],
    "final_status": "complete"
  }
}
```

---

## 10. Schema Versioning

The `run_meta.schema_version` field governs backwards compatibility for stored plan states.

| Version | Changes | Compatible with |
|:---|:---|:---|
| `1.0` | Initial schema | All MVP agents |

Breaking changes (adding required fields, removing fields, changing types) require a version bump. Migrations are applied to stored Postgres `plan_state` JSONB before the new version ships. Agents always read and write the schema version they were built against; the Orchestrator handles version negotiation if agents diverge.

---

## 9. Delivery Data Model (V1)

### 9.1 Postgres Tables

**Migration 007 â€” `delivery_requests`**

```sql
CREATE TABLE delivery_requests (
  id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id             UUID NOT NULL REFERENCES trip_requests(id),

  -- Contact channels (stored per plan, not per user â€” identity stays session-only)
  email                  TEXT,
  telegram_chat_id       TEXT,

  -- Status lifecycle
  status                 TEXT NOT NULL DEFAULT 'queued',
  -- Values: queued | rendering | sending | delivered | failed
  attempts               INTEGER NOT NULL DEFAULT 0,
  last_error             TEXT,

  -- Timing
  queued_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
  rendering_started_at   TIMESTAMPTZ,
  sending_started_at     TIMESTAMPTZ,
  delivered_at           TIMESTAMPTZ,

  -- Channel tracking
  channels_requested     TEXT[] NOT NULL,  -- ['email'] | ['telegram'] | ['email','telegram']
  channels_delivered     TEXT[] NOT NULL DEFAULT '{}',

  created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_delivery_requests_request_id ON delivery_requests(request_id);
-- Partial index for the delivery worker's inbox scan
CREATE INDEX idx_delivery_requests_active ON delivery_requests(status)
  WHERE status IN ('queued', 'rendering', 'sending');
```

**Migration 008 â€” `delivery_logs`**

```sql
CREATE TABLE delivery_logs (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  delivery_id       UUID NOT NULL REFERENCES delivery_requests(id),
  attempt           INTEGER NOT NULL,
  channel           TEXT NOT NULL,           -- 'email' | 'telegram'
  status            TEXT NOT NULL,           -- 'success' | 'failed'
  error_message     TEXT,
  provider_response JSONB,                   -- Resend API response / Telegram Bot API response
  duration_ms       INTEGER,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_delivery_logs_delivery_id ON delivery_logs(delivery_id);
```

**Migration 009 â€” `trip_requests` additions**

```sql
ALTER TABLE trip_requests
  ADD COLUMN delivery_email           TEXT,
  ADD COLUMN delivery_telegram_chat_id TEXT,
  ADD COLUMN delivery_requested_at    TIMESTAMPTZ;
-- Denormalized for quick "did this plan have delivery requested?" queries without a JOIN
```

### 9.2 Pydantic Models (Backend)

```python
# /backend/app/models/delivery.py

class DeliveryRequest(BaseModel):
    email: EmailStr | None = None
    telegram_chat_id: str | None = None

    @model_validator(mode="after")
    def at_least_one_channel(self):
        if not self.email and not self.telegram_chat_id:
            raise ValueError("Provide email, telegram_chat_id, or both")
        return self

class DeliveryResponse(BaseModel):
    delivery_id: str
    request_id: str
    queued_for: list[Literal["email", "telegram"]]
    status: Literal["queued"] = "queued"
    estimated_delivery_seconds: int = 30

class DeliveryStatusResponse(BaseModel):
    delivery_id: str
    status: Literal["queued", "rendering", "sending", "delivered", "failed"]
    queued_at: str
    delivered_at: str | None = None
    error: str | None = None
    channels: list[Literal["email", "telegram"]]

class DeliveryJob(BaseModel):
    """Internal model for Redis queue entries."""
    delivery_id: str
    request_id: str
    email: str | None
    telegram_chat_id: str | None
    queued_at: str
    attempts: int = 0
```

### 9.3 TypeScript Types

```typescript
// /shared/types/delivery.ts

export interface DeliveryRequest {
  email?: string;
  telegram_chat_id?: string;
}

export interface DeliveryResponse {
  delivery_id: string;
  request_id: string;
  queued_for: Array<"email" | "telegram">;
  status: "queued";
  estimated_delivery_seconds: number;
}

export interface DeliveryStatusResponse {
  delivery_id: string;
  status: "queued" | "rendering" | "sending" | "delivered" | "failed";
  queued_at: string;
  delivered_at: string | null;
  error: string | null;
  channels: Array<"email" | "telegram">;
}
```

---

## 10. MCP Tool Types (V1)

TypeScript interfaces for all 5 MCP tool input/output shapes. These are used by the frontend (for the MCP HTTP/SSE transport documentation) and by any TypeScript MCP client.

```typescript
// /shared/types/mcp.ts

export interface MCPPlanTripInput {
  brief: string;           // required; natural-language travel brief
  budget_usd?: number;     // optional override
  duration_days?: number;  // optional override
  cities?: string[];       // optional override
}

export interface MCPPlanTripOutput {
  request_id: string;
  status: "pending";
  constraints: Constraints;
  feasibility: "feasible" | "borderline" | "infeasible";
  estimated_completion_seconds: number;
  poll_hint: string;
  counter_proposals?: CounterProposal[];  // present only if infeasible
}

export interface MCPGetStatusInput {
  request_id: string;
}

export interface MCPGetStatusOutput {
  request_id: string;
  status: "pending" | "generating" | "review" | "complete" | "error";
  agents: Record<string, { status: string; progress: number; message?: string }>;
  repair_attempt: number;
  elapsed_seconds: number;
  itinerary_ready: boolean;
}

export interface MCPGetItineraryInput {
  request_id: string;
  version?: number;        // defaults to latest version
}

export interface MCPGetItineraryOutput {
  request_id: string;
  version: number;
  itinerary: Itinerary | null;            // null if still generating
  budget_breakdown: BudgetBreakdown | null;
  review_verdict: ReviewVerdict | null;
  itinerary_text: string | null;          // pre-rendered plain text for LLM consumption
}

export interface MCPRefinePlanInput {
  request_id: string;
  nudge: string;           // natural-language refinement instruction
}

export interface MCPRefinePlanOutput {
  new_request_id: string;
  original_request_id: string;
  nudge_interpreted_as: string;
  affected_agents: string[];
  status: "pending";
  poll_hint: string;
}

export interface MCPRequestDeliveryInput {
  request_id: string;
  email?: string;
  telegram_chat_id?: string;
}

export interface MCPRequestDeliveryOutput {
  delivery_id: string;
  queued_for: Array<"email" | "telegram">;
  status: "queued";
  estimated_delivery_seconds: number;
}
```

