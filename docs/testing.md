# Voyager AI â€” Testing Scenarios

> **Stack:** FastAPI (port 8001) + Vite/React (port 5173) Â· Groq LLM Â· PostgreSQL (Neon) Â· Redis (Upstash)
> **Base URL:** `http://localhost:8001/api/v1` (backend) Â· `http://localhost:5173` (frontend)

---

## Current Test Status

**Last reconciled with code:** 2026-06-20 PT / 2026-06-21 UTC

The scenarios below remain the manual and automation target list. The current repo now has stronger backend/eval coverage than this document originally described, but it still does not contain a full Playwright or Vitest suite for the frontend.

Latest local verification:

- `backend/.venv/Scripts/python -m pytest evals -q` -> 41 passed
- `backend/.venv/Scripts/python -m evals.eval_runner --offline --report` -> 49/50 cases passed, 98.0% pass rate, release gates green
- `backend/.venv/Scripts/python scripts/benchmark_release.py --offline --runs 10 --report` -> p50 862.0ms, p95 1752.15ms, median cost $0.000000, release gates green
- `backend/.venv/Scripts/python -m pytest backend/tests -q` -> 2 offline contract tests passed, 22 live-server smoke tests skipped while backend is stopped
- `backend/.venv/Scripts/python scripts/validate_openapi.py --write dist/openapi.json` -> passed
- `backend/.venv/Scripts/python -m ruff check backend/app backend/tests telegram_bot evals scripts` -> passed
- `npm.cmd run lint` -> passed
- `npm.cmd run type-check` -> passed
- `npm.cmd run build` -> passed
- `npm.cmd audit` -> 0 vulnerabilities

Live smoke coverage was also run against started backend/frontend servers and covered plan generation, SSE `state_snapshot`, completion redirect, map, PDF, sharing, translation guards, cost split, booking click, group invite/proposal, in-trip endpoints, delivery guards, and B2B auth.

Latest Docker Compose deployment smoke (2026-06-21):

- `docker compose up --build -d` -> Postgres, Redis, API, frontend, and `telegram_bot` running
- `GET http://localhost:8000/health` -> `{"status":"ok","version":"0.1.0"}`
- `GET http://localhost:5173/` -> 200
- Real plan generation completed with `status=complete`, `final_itinerary=true`, and review pass
- Map, PDF, share, persisted DB state, and Vite proxy checks passed
- Telegram `getMe` confirmed `username=voyagerai_mcp_bot`; webhook remained unset because local Compose is intentionally using long-polling

Known remaining test gaps:

- Frontend UI behavior is still mostly manually verified; add Playwright coverage for plan generation, stuck-stream recovery, map rendering, PDF/share buttons, and delivery UI.
- Backend `backend/tests/test_contracts.py` is deterministic and runs in CI. The rest of `backend/tests` are live smoke tests and should be run with backend/frontend services started before a release candidate is cut.
- Email deliverability has been manually verified with a successful test email.
- Telegram token ownership has been verified for `@voyagerai_mcp_bot`; webhook is not currently set, so the next Telegram gate is a real bot run via long-polling locally or webhook on a public HTTPS URL.
- Offline latency/cost measurements are now covered by `scripts/benchmark_release.py`; live/staging provider measurements are still pending. The 50-case offline release eval report passes the >=90% gate at 98.0%; one non-blocking case still misses a soft preference keyword (`zen`).

---

## Table of Contents

1. [Brief Parsing & Constraint Editing](#1-brief-parsing--constraint-editing)
2. [Plan Generation & SSE Streaming](#2-plan-generation--sse-streaming)
3. [Itinerary Screen](#3-itinerary-screen)
4. [Map View](#4-map-view)
5. [Plan Refinement (Nudge)](#5-plan-refinement-nudge)
6. [PDF Export](#6-pdf-export)
7. [Share Links](#7-share-links)
8. [Translation / Internationalisation](#8-translation--internationalisation)
9. [Delivery â€” Email & Telegram](#9-delivery--email--telegram)
10. [Group Collaboration](#10-group-collaboration)
11. [In-Trip Features](#11-in-trip-features)
12. [Saved Plans (My Itineraries)](#12-saved-plans-my-itineraries)
13. [B2B API Keys](#13-b2b-api-keys)
14. [Affiliate / Booking Click Tracking](#14-affiliate--booking-click-tracking)
15. [SSE Recovery & Reconnect](#15-sse-recovery--reconnect)
16. [Error & Edge Cases](#16-error--edge-cases)
17. [Automated Test Scenarios](#17-automated-test-scenarios)

---

## 1. Brief Parsing & Constraint Editing

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-01 | Happy-path brief | Enter "10 days in Japan, budget $3000, love temples and ramen, hate crowds" â†’ Submit | Constraints parsed: destination=Japan, duration_days=10, budget=3000, preferences=[temples, ramen], avoidances=[crowds]. Feasibility=feasible. Edit panel visible. |
| M-02 | Infeasible brief â€” too many cities, too short | "1 day visiting Tokyo, Kyoto, Osaka, Hiroshima, Nara" | Feasibility=infeasible. Counter-proposals shown (e.g., "5 days", "pick 2 cities"). User can select a counter-proposal to edit constraints. |
| M-03 | Borderline brief | "3 days Tokyo with $200 budget" | Feasibility=borderline. Warning shown ("Very tight budget â€” expect limited dining/accommodation options"). Still submittable. |
| M-04 | Edit cities chip | Parse any brief â†’ click a city chip â†’ delete it | City removed from constraints list. Generate button still active. |
| M-05 | Add preference chip | Parse brief â†’ type new preference in preferences field â†’ press Enter | New preference chip added. Visible in constraints panel. |
| M-06 | Add avoidance chip | Same flow for avoidances field | Avoidance chip added. |
| M-07 | Change duration | Parse brief â†’ edit duration_days field | Duration updates. Feasibility re-checked if applicable. |
| M-08 | Change budget | Parse brief â†’ edit budget amount and currency | Budget updates. Currency selector functional. |
| M-09 | Empty brief | Submit with blank input | Error shown: "Please describe your trip". No API call. |
| M-10 | Brief with no destination | "5 days somewhere nice, $2000 budget" | Backend either infers a destination or returns infeasible with suggestion to specify destination. |
| M-11 | Very long brief | Paste 500+ word itinerary description | Parsed without crash. Constraints extracted from key details. |
| M-12 | Generate button â†’ plan starts | Click "Plan Trip" after constraint review | Navigates to `/plan/:requestId`. StreamingScreen shows with agent activity panel. |

### Automated

```python
# POST /api/v1/plans
def test_brief_parsing_happy_path():
    # Assert: status=confirmed, constraints non-null, feasibility=feasible

def test_brief_parsing_infeasible_returns_counter_proposals():
    # Brief: "1 day visiting 6 cities"
    # Assert: feasibility=infeasible, counter_proposals[] non-empty

def test_brief_parsing_borderline():
    # Assert: feasibility=borderline, feasibility_note non-null

def test_brief_empty_string_returns_422():
    # POST {"user_brief": ""}
    # Assert: HTTP 422

def test_constraint_patch_updates_and_returns_new_constraints():
    # PATCH /plans/{id}/constraints {"cities": ["Tokyo"], "duration_days": 7}
    # Assert: HTTP 200, constraints.cities == ["Tokyo"]
```

---

## 2. Plan Generation & SSE Streaming

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-13 | Full pipeline happy path | Generate plan for "7 days Paris, $2500 budget" | All agents complete (Orchestrator, Destination Research, Logistics, Budget, Review). `plan_complete` or terminal `state_snapshot` arrives. The completed state is handed to the itinerary screen and the plan renders automatically. |
| M-14 | Agent progress bars | Watch StreamingScreen during generation | Each agent dot turns blue (running) then green (complete) in order. Progress percentage updates. |
| M-15 | Budget ticks appear live | Watch right panel during generation | Budget categories (stay, transport, food, activities, buffer) populate one by one as Budget agent runs. Running total increments. |
| M-16 | Repair loop visible | Generate plan that triggers review failure | "Refining plan (attempt 1)â€¦" shown in header. Repair agent bar shows. Second pass completes. |
| M-17 | SSE reconnect -> auto-render | Generate plan -> close tab mid-generation -> reopen URL | Reconnect sends `state_snapshot`; polling also checks terminal status. When `status` is `complete`, `complete_with_gap`, or `degraded`, the itinerary renders without manual reload. |
| M-18 | Impossible brief (backend rejects) | "Fly me to Mars in 3 days, budget $100" | `status=impossible_brief` returned. Error screen shown with message. No redirect to itinerary. |
| M-19 | Logistics stream panel | Watch right panel during generation | Transport segments (e.g., "Paris â†’ Lyon Â· TGV Â· 2h") appear as they are calculated. |
| M-20 | Review verdict banner | Plan completes with review pass | Green banner "Plan approved Â· Score 82/100" shown on itinerary. |
| M-21 | Review fail warning | Plan completes with review fail (score < 60) | Amber/red banner with `honest_gap` text shown. User-visible caveats listed. |

### Automated

```python
def test_sse_stream_emits_plan_complete():
    # POST /plans, then connect to /plans/{id}/stream
    # Consume events until plan_complete or timeout 120s
    # Assert: received agent_update for all 5 agents, received plan_complete

def test_sse_state_snapshot_on_connect_for_complete_plan():
    # After plan complete, reconnect to stream
    # Assert: first event is state_snapshot with status=complete

def test_get_plan_returns_final_itinerary_after_complete():
    # After plan_complete event, GET /plans/{id}
    # Assert: status=complete, final_itinerary non-null, final_itinerary.days[] non-empty

def test_orchestrator_persists_to_itineraries_table():
    # After plan_complete, query DB: SELECT * FROM itineraries WHERE request_id=?
    # Assert: row exists, plan_state is valid JSON, final_status in ('complete','complete_with_gap','degraded')
```

---

## 3. Itinerary Screen

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-22 | Day cards render | Open completed plan | All days visible. Each card shows: day number, city, theme, morning/afternoon/evening blocks with title + description. |
| M-23 | Day card image | Open plan generated after Pexels integration | Day card header shows destination photo. Gradient overlay ensures text legibility. |
| M-24 | Crowd tag visible | Open plan with crowd data | "Low/Medium/High" tag in top-right of day card image when crowd_level is set. |
| M-25 | Budget breakdown card | Scroll below day cards | Bar chart of stay/transport/food/activities/buffer. Currency label shown. |
| M-26 | Flight + Visa panel | Open plan with origin set | Flight estimate (price range, airline, duration) shown. Visa requirement (type, cost, processing days) shown. |
| M-27 | Map unavailable gracefully | Open plan where map API returns 404 | Map panel shows "Map unavailable" â€” no crash, no blank screen. |
| M-28 | Map loads with pins | Open plan with geocoded POIs | React-Leaflet map renders OSM tiles. Green circles = stay cities. Black dots = recommendations. Lines = transit routes. Clicking pin scrolls to day card. |
| M-29 | TopNavBar on itinerary | Check header on `/plan/:id` | Shows: "Voyager AI" logo Â· "My Itineraries" Â· locale selector Â· "â† New Trip" link. No scroll-anchor buttons (no "How It Works", "Connect AI"). |
| M-30 | "â† New Trip" resets | Click "â† New Trip" | Navigates to `/`. Landing screen loads clean. |
| M-31 | Refine button visible | Scroll to bottom of itinerary | "Refine" button visible above DeliveryBanner (not hidden underneath it). |
| M-32 | Version switcher | Open a plan with version > 1 | Version dropdown shown. Selecting previous version loads that plan variant. |
| M-33 | Caveats section | Open plan with user_visible_caveats | Yellow info box with caveats shown between budget card and day cards. |
| M-34 | Preference match summary | Open completed plan | Short paragraph summarising how plan matches preferences. |
| M-35 | Booking link opens correctly | Click "Book this" on a block with booking_url | Opens in new tab. Booking click tracked (`POST /events/booking-click`). |
| M-36 | Blank plan from My Itineraries (regression) | Open saved plan from `/itineraries` | Full itinerary renders. No blank white screen. (Tests ISS-037 fix.) |

### Automated

```python
def test_get_plan_404_returns_proper_error():
    # GET /plans/nonexistent-uuid
    # Assert: HTTP 404, detail message present

def test_itinerary_days_have_required_fields():
    # After plan complete, GET /plans/{id}
    # For each day in final_itinerary.days:
    # Assert: day, city, theme, blocks[] all non-null; estimated_day_cost >= 0

def test_trip_summary_fields_present():
    # Assert: destination, duration_days, cities[], estimated_total, budget_currency all set

def test_review_verdict_score_in_range():
    # Assert: review_verdict.score between 0 and 100
```

---

## 4. Map View

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-37 | Map endpoint returns GeoJSON | `GET /api/v1/plans/{id}/map` in browser | `{ "type": "FeatureCollection", "features": [...] }` returned. Features include Point (stays, recommendations) and LineString (transit). |
| M-38 | Map loads tiles | Click "Map" toggle on itinerary | OSM tiles load. No grey grid. |
| M-39 | Map pin scroll | Click a stay city pin on map | Page smoothly scrolls to matching day card (`data-day-city` attribute). |
| M-40 | Map unavailable â€” no crash | Open plan where `/map` returns 404 | "Map unavailable" shown. Rest of itinerary renders normally. |
| M-41 | Toggle between List and Map | Click "Map" then "List" | Switches between day cards and full-page map without crash. |

### Automated

```python
def test_map_endpoint_returns_geojson():
    # GET /plans/{id}/map (after plan complete)
    # Assert: HTTP 200, type=FeatureCollection, features[] non-empty

def test_map_features_have_coordinates():
    # For each feature: geometry.coordinates non-null, length >= 2

def test_map_404_for_unknown_plan():
    # GET /plans/nonexistent/map
    # Assert: HTTP 404

def test_map_view_does_not_crash_on_404(page):  # Playwright
    # Navigate to plan where map returns 404
    # Assert: page does NOT go blank; "Map unavailable" text visible
```

---

## 5. Plan Refinement (Nudge)

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-42 | Open Refine panel | Click "Refine" button | FloatingNudgeInput opens. Text field focused. |
| M-43 | Submit nudge | Type "Add more museum visits on day 2 and 3" â†’ Submit | `PATCH /plans/{id}/refine` called. New `request_id` returned. Navigate to new plan. StreamingScreen shows for new version. |
| M-44 | Affected days highlight | Watch day cards during refinement | Day cards for affected days pulse/highlight while new version generates. |
| M-45 | Version history | After refinement, check version switcher | Version 2 (or higher) selected. Version 1 accessible in dropdown. |
| M-46 | Budget nudge | "Reduce budget by $500" | Budget agent re-runs. New budget breakdown shown. |
| M-47 | City change nudge | "Remove Osaka, add Hiroshima" | Logistics + Destination Research re-run for changed cities. New stay plan. |
| M-48 | Close Refine without submitting | Press âœ• / Escape | FloatingNudgeInput closes. Refine button visible again. |
| M-49 | Empty nudge | Open Refine panel â†’ Submit with blank text | Validation error shown. No API call. |

### Automated

```python
def test_refine_returns_new_request_id():
    # PATCH /plans/{id}/refine {"nudge": "add more food options"}
    # Assert: HTTP 200, new_request_id != original_request_id, version == original_version + 1

def test_refine_affected_days_non_empty():
    # Assert: affected_days[] non-empty for day-specific nudge

def test_versions_endpoint_lists_all_versions():
    # After refine, GET /plans/{id}/versions
    # Assert: array length == 2, both have review_pass and final_status

def test_refine_empty_nudge_returns_422():
    # PATCH /plans/{id}/refine {"nudge": ""}
    # Assert: HTTP 422
```

---

## 6. PDF Export

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-50 | Download PDF | `GET /api/v1/plans/{id}/pdf` in browser | PDF file downloads. Opens in PDF viewer. Contains cover page (destination, dates) and per-day pages. |
| M-51 | PDF multi-page | Open downloaded PDF | At minimum: cover page + one page per day. Day titles, activity blocks, costs visible. |
| M-52 | PDF via delivery | Queue delivery with email channel | Email received with PDF attachment. PDF readable. |
| M-53 | PDF on Windows (fpdf2) | Generate PDF on Windows machine | PDF generated without native dependency errors (no WeasyPrint GTK errors). |

### Automated

```python
def test_pdf_endpoint_returns_pdf_content_type():
    # GET /plans/{id}/pdf
    # Assert: HTTP 200, Content-Type == application/pdf

def test_pdf_is_valid_pdf_bytes():
    # Assert: response body starts with b"%PDF-"

def test_pdf_not_empty():
    # Assert: len(response.body) > 1024  # at least 1KB
```

---

## 7. Share Links

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-54 | Create share link | Click Share button on itinerary | `POST /plans/{id}/share` called. Share URL copied to clipboard. Toast "Link copied!" shown for 3 s. |
| M-55 | Open shared plan | Open share URL in incognito tab | `/share/:token` route loads. Full itinerary visible. No refinement button. No delivery banner. |
| M-56 | Share token reuse | Click Share on same plan twice | Same token returned (not a new one). Same URL. |
| M-57 | Expired share token | Manually update DB: set share_expires_at = now() - 1 day | `GET /plans/share/{token}` returns 404 or 410. Frontend shows "Link expired" message. |
| M-58 | Share error feedback | Force share to fail (disconnect DB) | Inline error shown on ShareBar. No silent failure. |
| M-59 | Shared plan read-only | Open shared plan | No "Refine" button. No DeliveryBanner. No GroupPanel. No InTripPanel. |

### Automated

```python
def test_create_share_returns_token_and_url():
    # POST /plans/{id}/share
    # Assert: HTTP 200, share_token non-empty, share_url contains token

def test_share_token_idempotent():
    # POST twice on same plan_id
    # Assert: both responses have same share_token

def test_get_shared_plan_returns_read_only_plan():
    # GET /plans/share/{token}
    # Assert: HTTP 200, read_only=True, plan.final_itinerary non-null

def test_get_shared_plan_expired_token_returns_404():
    # Update DB expiry to past, then GET /plans/share/{token}
    # Assert: HTTP 404

def test_share_requires_complete_plan():
    # POST /plans/{id}/share on a plan with status=generating
    # Assert: HTTP 409 or 422
```

---

## 8. Translation / Internationalisation

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-60 | Generate plan in French | Set locale to "fr" in LocaleSelector â†’ generate plan | Itinerary text (day themes, activity descriptions, trip summary) generated in French. |
| M-61 | "View in FR â†’" button | Generate plan with locale=en â†’ change locale to fr â†’ open existing plan | "View in FR â†’" button appears next to Share. |
| M-62 | Inline translation loads | Click "View in FR â†’" | Button shows "Translatingâ€¦" â†’ content switches to French in-page. No new tab. No raw JSON. |
| M-63 | "View original" resets | Click "View original" after translation | Itinerary reverts to English. |
| M-64 | Translation loading state | Click translate on slow network | Button disabled + "Translatingâ€¦" text during fetch. |
| M-65 | Unsupported locale rejected | `GET /plans/{id}/translated?locale=xx` | HTTP 400: "Unsupported locale 'xx'. Supported: [de, en, es, fr, ...]" |
| M-66 | English locale no-op | `GET /plans/{id}/translated?locale=en` | Returns original itinerary as-is. source="original". No LLM call. |
| M-67 | Translation cached | Call translated endpoint twice for same plan + locale | Second call much faster (DB cache hit). source="cache" in response. |
| M-68 | Japanese plan | Set locale to "ja" â†’ generate plan | All text including POI names and descriptions in Japanese. Budget in JPY if applicable. |

### Automated

```python
def test_translate_endpoint_returns_itinerary_object():
    # GET /plans/{id}/translated?locale=fr
    # Assert: HTTP 200, body.itinerary.trip_summary non-null, body.locale=="fr"

def test_translate_unsupported_locale_returns_400():
    # GET /plans/{id}/translated?locale=klingon
    # Assert: HTTP 400

def test_translate_english_returns_original_source():
    # GET /plans/{id}/translated?locale=en
    # Assert: body.source == "original"

def test_translate_cached_on_second_call():
    # Call twice; second call: Assert body.source == "cache"

def test_translate_requires_complete_plan():
    # GET /plans/{pending-id}/translated?locale=fr
    # Assert: HTTP 409

def test_locale_selector_sets_locale_in_brief_request():  # Integration
    # POST /plans {"user_brief": "...", "locale": "ja"}
    # After plan complete, GET /plans/{id} â†’ final_itinerary should have Japanese text
```

---

## 9. Delivery â€” Email & Telegram

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-69 | Queue email delivery | Open DeliveryBanner â†’ enter email â†’ click "Send" | `POST /plans/{id}/delivery` called. Banner shows "Queuedâ€¦". Status polls update to "Delivered". Email arrives with PDF. |
| M-70 | Queue Telegram delivery | Click Telegram delivery option in banner | Bot link shown (`t.me/voyagerai_mcp_bot`). User starts bot â†’ delivery sent. |
| M-71 | Email delivery status poll | Watch DeliveryBanner after queueing | Status cycles: queued â†’ delivering â†’ delivered. |
| M-72 | Invalid email rejected | Enter "notanemail" in delivery field | Frontend validation error. No API call. |
| M-73 | Rate limit (3/hour) | Queue 4th delivery for same plan within 1 hour | HTTP 429 returned. Banner shows rate limit message. |
| M-74 | Delivery retry on failure | Configure Resend with bad key â†’ queue delivery | Backend retries up to 3 times. After exhaustion, status=failed. Banner shows failure. |
| M-75 | Telegram bot username correct | Click Telegram button | Opens `t.me/voyagerai_mcp_bot` (not VoyagerAIBot or wrong username). |
| M-76 | Email domain not verified (Resend) | FROM_EMAIL domain not verified in Resend | Delivery fails with HTTP 422 from Resend. Status=failed in banner. Action: verify mohdammar.com in Resend dashboard. |

### Automated

```python
def test_delivery_queue_returns_delivery_id():
    # POST /plans/{id}/delivery {"channels": ["email"], "email": "test@example.com"}
    # Assert: HTTP 202, delivery_id non-empty

def test_delivery_status_poll():
    # GET /plans/{id}/delivery/{delivery_id}
    # Assert: HTTP 200, status in ('queued','delivering','delivered','failed')

def test_delivery_rate_limit():
    # POST 4 deliveries within 1 hour for same plan
    # Assert: 4th returns HTTP 429

def test_delivery_invalid_email_returns_422():
    # POST {"channels": ["email"], "email": "not-an-email"}
    # Assert: HTTP 422
```

---

## 10. Group Collaboration

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-77 | Open Group panel | Scroll to Group section on itinerary | GroupPanel visible. "Invite collaborator" form shown. |
| M-78 | Invite collaborator | Enter name, email, role=viewer â†’ Submit | `POST /plans/{id}/collaborators` called. Invite email sent. Invite token generated. |
| M-79 | Invite without email | Enter name only, no email â†’ Submit | Collaborator added without email (email optional). |
| M-80 | List collaborators | After invite, check collaborators list | Invitee shown with name, role, "pending" status (until they join). |
| M-81 | Remove collaborator | Click remove on a collaborator | `DELETE /plans/{id}/collaborators/{id}`. Collaborator removed from list. |
| M-82 | Propose budget change | Group member clicks "Propose" â†’ changes budget | `POST /plans/{id}/proposals` with field=budget_amount. Proposal shown as pending. |
| M-83 | Accept proposal | Owner clicks "Accept" on pending proposal | `PATCH /plans/{id}/proposals/{id}` with status=accepted. Constraints updated. |
| M-84 | Reject proposal | Owner clicks "Reject" | Proposal status=rejected. Constraints unchanged. |
| M-85 | Cost split | Click "Split Cost" | `POST /plans/{id}/cost-split` called. Per-person breakdown shown (total Ã· travelers). |
| M-86 | Invite link resolve | Open invite URL from email | `GET /invites/{token}` resolves. Shows plan summary and join button. |
| M-87 | Expired invite link | Open invite link after 7 days | HTTP 404. "Invite has expired" message. |

### Automated

```python
def test_invite_collaborator_creates_record():
    # POST /plans/{id}/collaborators {"display_name": "Alice", "role": "viewer", "email": "alice@example.com"}
    # Assert: HTTP 201, invite_token non-empty

def test_list_collaborators():
    # GET /plans/{id}/collaborators
    # Assert: HTTP 200, array, each item has display_name, role, joined_at or invite_expires_at

def test_delete_collaborator():
    # DELETE /plans/{id}/collaborators/{collab_id}
    # Assert: HTTP 204

def test_cost_split_returns_per_person_amount():
    # POST /plans/{id}/cost-split (plan has travelers=2, estimated_total=1000)
    # Assert: per_person == 500

def test_propose_constraint_change():
    # POST /plans/{id}/proposals {"field": "budget_amount", "new_value": 2000}
    # Assert: HTTP 201, status=pending

def test_accept_proposal_updates_constraints():
    # PATCH /plans/{id}/proposals/{id} {"status": "accepted"}
    # GET /plans/{id} â†’ Assert: constraints.budget.amount == 2000
```

---

## 11. In-Trip Features

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-88 | Activate trip | Click "Start Trip" in InTripPanel | `POST /plans/{id}/activate`. trip_mode=active. current_day=1. Day 1 card highlighted. |
| M-89 | Mark day complete | Click "Complete Day 1" | `POST /plans/{id}/days/1/complete`. Day card shows "Done" badge. current_day advances to 2. |
| M-90 | Completed day badge | Open itinerary after completing day 1 | Day 1 card shows green "Done" badge. Card slightly faded (opacity-70). |
| M-91 | Weather forecast | In InTripPanel, check weather section | `GET /plans/{id}/weather?city=Paris&days=5`. 5-day forecast tiles shown with temp + condition. |
| M-92 | Flight status | Click "Check flight status" â†’ enter flight number | `GET /plans/{id}/flight-status?flight=AF123`. Status shown (on-time / delayed / gate). |
| M-93 | In-trip replan | Click "Replan from here" | `POST /plans/{id}/replan`. New plan generated from current_day onwards. |
| M-94 | Mobile view | `GET /api/v1/plans/{id}/mobile` | Returns: current_day, today_summary (day card for current day), days_remaining, completed_days count. |
| M-95 | Trip not yet activated | Open InTripPanel on new plan | "Start Trip" button shown. No day completion controls. |

### Automated

```python
def test_activate_trip_sets_mode_and_day():
    # POST /plans/{id}/activate
    # Assert: HTTP 200, trip_mode=active, current_day=1

def test_complete_day_advances_current_day():
    # POST /plans/{id}/days/1/complete
    # GET trip_requests where id={id}
    # Assert: current_day == 2

def test_mobile_view_returns_today_summary():
    # GET /plans/{id}/mobile (after activate)
    # Assert: HTTP 200, current_day non-null, today_summary non-null

def test_weather_endpoint_returns_forecast():
    # GET /plans/{id}/weather?city=Tokyo&days=5
    # Assert: HTTP 200, len(forecast) == 5, each has temp + condition

def test_replan_creates_new_request():
    # POST /plans/{id}/replan {"trigger_reason": "weather", "day_number": 3}
    # Assert: HTTP 202, new_request_id non-null
```

---

## 12. Saved Plans (My Itineraries)

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-96 | Plan auto-saved | Complete a plan â†’ navigate to `/itineraries` | Plan appears in list with destination, duration, cities, total cost. |
| M-97 | Open saved plan | Click plan card in My Itineraries | Navigates to `/plan/:requestId`. Itinerary loads (if still in Redis) or fetches from DB. |
| M-98 | Plan expired from Redis | Open saved plan after 4+ hours | Backend fetches from `itineraries` DB table. Full itinerary shown. No blank screen. |
| M-99 | Max 20 plans | Save 21 plans | Oldest plan removed from localStorage list. Only 20 shown. |
| M-100 | Empty state | No plans saved | "No saved itineraries yet" message. Link to generate first plan. |
| M-101 | Delete from list | (If delete UI exists) | Plan removed from localStorage. Itinerary still accessible via direct URL. |

### Automated

```python
def test_itinerary_persisted_to_db_after_complete():
    # After plan_complete event, query DB
    # Assert: SELECT count(*) FROM itineraries WHERE request_id=? == 1

def test_get_plan_falls_back_to_db_when_redis_expired():
    # Manually delete from Redis (or use a very old plan)
    # GET /plans/{id}
    # Assert: HTTP 200, status=complete, final_itinerary non-null

def test_upsert_saved_plan_deduplicates():  # Frontend unit
    # Call upsertSavedPlan({id: "123", ...}) twice
    # Assert: localStorage has only 1 entry for id "123"
```

---

## 13. B2B API Keys

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-102 | Create API key | `POST /api/v1/b2b/api-keys` with admin token | Key returned in plaintext once. key_prefix (first 8 chars) shown. |
| M-103 | List API keys | `GET /api/v1/b2b/api-keys` | Keys listed with prefix, tier, rate_limit_per_min, is_active. No plaintext keys. |
| M-104 | Use API key | Add `X-API-Key: <key>` header to plan request | Plan created. Usage tracked in api_key_usage table. |
| M-105 | Revoke API key | `DELETE /api/v1/b2b/api-keys/{id}` | key.is_active = false. Further requests with this key return 403. |
| M-106 | Rate limit per minute | Exceed rate_limit_per_min for key | HTTP 429 returned. Retry-After header present. |
| M-107 | Usage stats | `GET /api/v1/b2b/api-keys/{id}/usage` | Daily breakdown: plans_generated, api_calls, cost_usd. Last 30 days shown. |
| M-108 | Expired key | Key with expires_at in the past | HTTP 403. |

### Automated

```python
def test_create_api_key_returns_plaintext_once():
    # POST /b2b/api-keys {"label": "test", "tier": "free"}
    # Assert: HTTP 201, "key" field in response (full key)
    # GET /b2b/api-keys â†’ Assert: no "key" field, only "key_prefix"

def test_revoked_key_returns_403():
    # DELETE /b2b/api-keys/{id}, then use key
    # Assert: HTTP 403

def test_rate_limit_enforced():
    # Key with rate_limit_per_min=2 â†’ make 3 requests in 1 minute
    # Assert: 3rd request returns HTTP 429
```

---

## 14. Affiliate / Booking Click Tracking

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-109 | Click tracked | Click "Book this" on activity block with booking_url | `POST /api/v1/events/booking-click` fired. Response contains tracked_url. |
| M-110 | Click summary | `GET /api/v1/events/booking-clicks/{request_id}` | Returns total clicks, by-partner breakdown, estimated commission total. |
| M-111 | Click without booking_url | Activity block has no booking_url | "Book this" button not rendered. No click event. |

### Automated

```python
def test_record_booking_click():
    # POST /events/booking-click {"request_id": id, "partner": "booking.com", "item_name": "Hotel X", "city": "Paris"}
    # Assert: HTTP 200, click_id non-empty

def test_booking_clicks_summary():
    # After recording 3 clicks, GET /events/booking-clicks/{id}
    # Assert: HTTP 200, total_clicks == 3
```

---

## 15. SSE Recovery & Reconnect

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-112 | SSE drops mid-generation | Kill backend mid-plan â†’ restart | Frontend shows "Reconnectingâ€¦". After backend restarts, polling fires every 3 s. When plan completes, the completed state renders in the itinerary view without manual reload. |
| M-113 | SSE connects to completed plan | Open `/plan/:id` for a complete plan | `state_snapshot` received with `status=complete` -> `isComplete=true`; completed state renders as itinerary immediately. No waiting for `plan_complete` event. |
| M-114 | Polling catches complete_with_gap | Plan completes with `final_status=complete_with_gap` during SSE error | Polling checks `['complete', 'complete_with_gap', 'degraded']`. Redirects correctly. |
| M-115 | Stuck on impossible_brief | Plan returns impossible_brief after SSE error | Polling does not redirect. Error state shown with explanation. |

### Automated

```python
def test_state_snapshot_triggers_navigate_if_complete():  # Frontend unit
    # Simulate receiving state_snapshot with status=complete
    # Assert: isComplete == True in usePlanStream state

def test_polling_handles_complete_with_gap():
    # Mock api.getPlan to return {status: 'complete_with_gap'}
    # Assert: navigate() called

def test_sse_on_error_sets_is_error():  # Frontend unit
    # Simulate EventSource onerror
    # Assert: isError == True, polling interval starts
```

---

## 16. Error & Edge Cases

### Manual

| ID | Scenario | Steps | Expected |
|----|----------|-------|----------|
| M-116 | Groq API key invalid | Set invalid GROQ_API_KEY â†’ generate plan | Error shown. Status=error. Friendly message: "Plan generation failed â€” please try again." |
| M-117 | Redis unreachable | Kill Redis connection â†’ generate plan | Backend returns 503 or plan fails gracefully. Error state on StreamingScreen. |
| M-118 | Database unreachable | Kill DB connection â†’ open saved plan | Plan falls back gracefully or shows "Plan temporarily unavailable". |
| M-119 | Very large budget | "1 year around the world, budget $1,000,000" | Plan generated without crash. Budget breakdown in millions. |
| M-120 | Single city single day | "1 day in Amsterdam" | Plan generated with 1 day card. Day type = full or flexible. |
| M-121 | Non-Latin destination | "5 days in æ±äº¬" (Japanese input) | Destination parsed as Tokyo. Plan generated normally. |
| M-122 | XSS in brief | Enter `<script>alert(1)</script>` in brief field | Rendered as escaped text. No script execution. |
| M-123 | SQL injection in brief | Enter `'; DROP TABLE itineraries; --` in brief | Parameterised queries prevent injection. Plan parsed normally or returns feasibility error. |
| M-124 | 404 on unknown route | Navigate to `/plan/00000000-0000-0000-0000-000000000000` | ItineraryScreen shows StreamingScreen ("Reconnectingâ€¦") then after polling exhaustion shows a proper "Plan not found" state â€” not blank white screen. |
| M-125 | Tab refresh mid-generation | Refresh browser during SSE | Plan continues on backend. Frontend reconnects. Resumes from current state. |
| M-126 | Multiple tabs same plan | Open `/plan/:id` in two tabs simultaneously | Both tabs show same itinerary. No conflicts. |

### Automated

```python
def test_health_endpoint():
    # GET /health
    # Assert: HTTP 200

def test_plan_creation_rate_limit():
    # Create FREE_TIER_PLANS_PER_DAY+1 plans in same session
    # Assert: last request returns HTTP 429

def test_xss_in_brief_sanitised():
    # POST {"user_brief": "<script>alert(1)</script>5 days Paris"}
    # GET /plans/{id} â†’ final_itinerary text should not contain <script>

def test_sql_injection_in_brief_safe():
    # POST {"user_brief": "'; DROP TABLE itineraries; --"}
    # Assert: HTTP 200 (parsed as text), itineraries table still exists

def test_invalid_uuid_returns_404():
    # GET /plans/not-a-uuid
    # Assert: HTTP 422 or 404
```

---

## 17. Automated Test Scenarios

> The following can be implemented as a pytest suite in `backend/tests/` and Vitest/Playwright suite in `frontend/src/tests/`.

### Backend â€” Unit Tests

```
tests/
  unit/
    test_budget_arithmetic.py       â€” estimated_total == sum of categories
    test_review_score_bounds.py     â€” score always 0â€“100
    test_locale_detection.py        â€” Accept-Language header parsing priority
    test_share_token_expiry.py      â€” token generates valid future expiry
    test_invite_token_expiry.py     â€” 7-day expiry from creation
    test_pdf_renders_non_empty.py   â€” fpdf2 returns >1KB valid PDF
    test_crowd_level_enum.py        â€” only 'low'/'medium'/'high' accepted
    test_plan_status_transitions.py â€” valid status flow (pendingâ†’confirmedâ†’generatingâ†’complete)
    test_api_key_hash.py            â€” SHA-256 hash stored, not plaintext
    test_day_cost_sum.py            â€” sum(days.estimated_day_cost) â‰ˆ budget.estimated_total
```

### Backend â€” Integration Tests

```
tests/
  integration/
    test_plan_full_pipeline.py      â€” POST â†’ SSE â†’ complete â†’ GET plan â†’ assert final_itinerary
    test_delivery_email_queued.py   â€” mock Resend, assert delivery_request row created
    test_delivery_retry_logic.py    â€” simulate Resend 500, assert 3 retries then failed status
    test_share_flow.py              â€” create share â†’ GET via token â†’ read_only=True
    test_refine_creates_version.py  â€” refine â†’ new request_id â†’ version == old_version + 1
    test_translation_cache.py       â€” translate â†’ DB row created â†’ second call hits cache
    test_cost_split_state_fallback.py â€” POST cost-split reads Redis state or persisted itinerary fallback
    test_db_fallback_for_expired.py â€” delete from Redis â†’ GET plan â†’ falls back to itineraries table
    test_map_geojson_valid.py       â€” GET /map â†’ valid GeoJSON FeatureCollection
    test_booking_click_tracked.py   â€” POST click â†’ DB row â†’ GET summary returns count
```

### Frontend â€” Unit Tests (Vitest)

```
src/tests/
  unit/
    usePlanStream.test.ts           â€” state_snapshot with status=complete sets isComplete=true
    usePlanStream.test.ts           â€” plan_complete event sets isComplete=true
    usePlanStream.test.ts           â€” onerror fires â†’ isError=true
    MapView.test.tsx                â€” 404 response sets error state, no crash
    upsertSavedPlan.test.ts         â€” deduplicates by id, caps at 20
    getStoredLocale.test.ts         â€” returns 'en' when nothing set
    StreamingScreen.test.tsx        â€” polling stops and navigate called when status=complete
    ItineraryScreen.test.tsx        â€” renders displayItinerary from translatedItinerary when set
```

### Frontend â€” E2E Tests (Playwright)

```
e2e/
    01_landing_to_plan.spec.ts      â€” Enter brief â†’ constraints shown â†’ submit â†’ streaming starts
    02_streaming_to_itinerary.spec.ts â€” Wait for plan_complete â†’ itinerary renders â†’ day cards visible
    03_map_unavailable_no_crash.spec.ts â€” Mock map 404 â†’ page renders without blank screen
    04_translation_inline.spec.ts   â€” Set locale fr â†’ generate â†’ click "View in FR â†’" â†’ content in French
    05_share_link_opens.spec.ts     â€” Create share â†’ open in new tab â†’ read-only view
    06_refine_creates_version.spec.ts â€” Submit nudge â†’ new plan generates â†’ version 2 shown
    07_my_itineraries_opens.spec.ts â€” Generate plan â†’ navigate to /itineraries â†’ plan listed â†’ click â†’ itinerary loads
    08_delivery_banner_email.spec.ts â€” Enter email in DeliveryBanner â†’ submit â†’ status shows queued
    09_topnav_on_itinerary.spec.ts  â€” On /plan/:id â†’ "â† New Trip" shown â†’ click â†’ lands on /
    10_refine_button_visible.spec.ts â€” Scroll to bottom of itinerary â†’ Refine button above delivery banner
```

---

## Quick Smoke Test Checklist

Run after every deployment or major change:

- [ ] `GET /health` returns 200
- [ ] Submit a 5-day brief â†’ constraints parsed â†’ plan submitted
- [ ] SSE events flow (at least one `agent_update` received)
- [ ] Plan completes â†’ itinerary renders without manual reload
- [ ] Itinerary renders day cards (no blank screen)
- [ ] Map shows "Map unavailable" or renders tiles (no crash)
- [ ] PDF download returns a valid PDF
- [ ] Share link creates token, opens in new tab as read-only
- [ ] My Itineraries lists the plan
- [ ] Refine button visible above delivery banner
- [ ] TopNavBar on `/plan/:id` shows "â† New Trip" not scroll anchors

---

## Test Environment Setup

```bash
# Backend
cd backend
cp .env.example .env   # fill in GROQ_API_KEY, DATABASE_URL, REDIS_URL
.venv/Scripts/python -m pytest tests/ -v

# Frontend unit
cd frontend
npm run test

# Frontend E2E (requires both servers running)
cd frontend
npx playwright test

# Start servers for E2E
# Terminal 1: cd backend && .venv/Scripts/python -m uvicorn app.main:app --port 8001
# Terminal 2: cd frontend && npm run dev
```

### Useful curl one-liners

```bash
# Create a plan
curl -X POST http://localhost:8001/api/v1/plans \
  -H "Content-Type: application/json" \
  -d '{"user_brief": "7 days Japan, temples and ramen, $2500 budget"}'

# Get plan state
curl http://localhost:8001/api/v1/plans/{request_id}

# Stream events
curl -N http://localhost:8001/api/v1/plans/{request_id}/stream

# Get map GeoJSON
curl http://localhost:8001/api/v1/plans/{request_id}/map

# Download PDF
curl -o plan.pdf http://localhost:8001/api/v1/plans/{request_id}/pdf

# Create share link
curl -X POST http://localhost:8001/api/v1/plans/{request_id}/share

# Translate to French
curl "http://localhost:8001/api/v1/plans/{request_id}/translated?locale=fr"

# Cost split
curl -X POST http://localhost:8001/api/v1/plans/{request_id}/cost-split
```

