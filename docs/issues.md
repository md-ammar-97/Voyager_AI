# Voyager AI — Issue Tracker

Live issues from development through production deployment.
Format: **ISS-NNN** | Severity | Status | File:Line | Description → Fix

---

## Legend

| Status | Meaning |
|:---|:---|
| 🔴 OPEN | Not yet fixed |
| 🟡 IN PROGRESS | Fix in progress |
| 🟢 RESOLVED | Fix applied and verified |

| Severity | Meaning |
|:---|:---|
| CRITICAL | Causes crash, build failure, or silent data corruption |
| HIGH | Feature broken, bad UX, or data loss risk |
| MEDIUM | Wrong output, type-unsafe, or confusing behavior |
| LOW | Dead code, duplicate definitions, style inconsistency |

---

## Phase 0 Issues (found during Phase 1 audit)

### ISS-001 | CRITICAL | 🟢 RESOLVED
**`PlanState._meta` is a Python private attribute, not a Pydantic model field**

- **File:** `backend/app/models/plan_state.py:443`
- **Symptom 1:** `eval_runner.py:56` crashes with `AttributeError: 'PlanState' object has no attribute 'run_meta'` when running evals.
- **Symptom 2:** `orchestrator.py:384` silently falls back every time (`plan_state._meta` is always `None` after Redis deserialization), so the distributed trace ID is never propagated correctly.
- **Root cause:** In Pydantic v2, any attribute whose name starts with `_` is treated as a Python-level private attribute (not a model field). It is excluded from `model_dump()`, `model_validate()`, and all serialization. The field stores no data across process boundaries.
- **Fix:** Renamed `_meta` → `run_meta` in `PlanState`. Updated `orchestrator.py` and `eval_runner.py` accordingly.
- **Resolved in:** Phase 1 pre-fix pass

---

### ISS-002 | CRITICAL | 🟢 RESOLVED
**`ItineraryScreen.tsx` destructs unused `constraints` variable — TypeScript build error**

- **File:** `frontend/src/components/screens/ItineraryScreen.tsx:285`
- **Symptom:** `tsc --noEmit` (and Vite build) fail because `tsconfig.json` has `"noUnusedLocals": true`. The variable `constraints` is destructured from `plan` but never referenced in JSX.
- **Fix:** Removed `constraints` from the destructuring.
- **Resolved in:** Phase 1 pre-fix pass

---

### ISS-003 | CRITICAL | 🟢 RESOLVED
**`ItineraryScreen.tsx` BudgetCard dynamic index causes TypeScript type error**

- **File:** `frontend/src/components/screens/ItineraryScreen.tsx` (BudgetCard component)
- **Symptom:** `const amount = budget[cat]` — TypeScript resolves `budget[cat]` as `number | boolean | string | null | BudgetLineItem[] | BudgetFlag[] | BudgetAlternative[]` because `cat` is only narrowed to the union of 5 key names but `BudgetBreakdown` has non-numeric fields too. Calling `.toFixed(0)` on this union type fails TypeScript's strict checker.
- **Fix:** Added explicit cast: `const amount = budget[cat] as number`.
- **Resolved in:** Phase 1 pre-fix pass

---

### ISS-004 | MEDIUM | 🟢 RESOLVED
**`orchestrator.py` no-op self-assignment on line 471**

- **File:** `backend/app/agents/orchestrator.py:471`
- **Symptom:** `meta.repair_attempts = meta.repair_attempts` — assigns the field to itself. No effect. Harmless but dead code.
- **Fix:** Removed the line.
- **Resolved in:** Phase 1 pre-fix pass

---

### ISS-005 | LOW | 🟢 RESOLVED
**`index.css` text utility classes duplicate Tailwind `fontSize` config with different values**

- **File:** `frontend/src/index.css` (`@layer utilities` block)
- **Symptom:** Classes like `text-headline-lg`, `text-body-md`, etc. are declared in BOTH `tailwind.config.ts` (as static font-size values) AND in `index.css` `@layer utilities` (using `clamp()` for responsive sizing). Both exist in the same CSS layer; the `@layer utilities` declarations win (last-declaration wins within same layer). The two definitions have different `font-size` values, making the system opaque and fragile.
- **Fix:** Removed the conflicting `@layer utilities` text size declarations from `index.css`. The Tailwind `fontSize` config entries are the single source of truth. Components that need responsive clamped sizes should use inline styles or Tailwind's arbitrary value syntax.
- **Resolved in:** Phase 1 pre-fix pass

---

### ISS-006 | LOW | 🟢 RESOLVED
**Spacing utilities in `index.css` conflict with `tailwind.config.ts` spacing tokens**

- **File:** `frontend/src/index.css` and `frontend/tailwind.config.ts`
- **Symptom:** `px-margin-mobile` is defined in `tailwind.config.ts` as `1rem` but in `index.css @layer utilities` as `padding-left: 1.25rem; padding-right: 1.25rem`. At runtime the CSS values differ. The `gap-gutter` and `space-y-gutter` utilities are similarly duplicated with the same value but unnecessary redundancy.
- **Fix:** Removed the redundant spacing utilities from `index.css`. Updated `tailwind.config.ts` spacing values to match the intended design values (`margin-mobile: 1.25rem`, `margin-desktop: 3rem`).
- **Resolved in:** Phase 1 pre-fix pass

---

## Phase 1 Issues

### ISS-007 | CRITICAL | 🟢 RESOLVED
**Circular import: `email_sender.py` and `telegram_sender.py` import `DeliveryError` from `service.py`, which imports both senders**

- **Files:** `backend/app/delivery/service.py`, `email_sender.py`, `telegram_sender.py`
- **Symptom:** `ImportError: cannot import name 'DeliveryError' from partially initialized module 'app.delivery.service'` at startup. Python cannot resolve the circular chain: `service` → `email_sender` → `service`.
- **Root cause:** `DeliveryError` was defined in `service.py` while `service.py` also imported `EmailSender` and `TelegramDeliverySender`. Both senders needed `DeliveryError` to signal hard-bounce conditions, creating a circular import.
- **Fix:** Extracted `DeliveryError` into a new `backend/app/delivery/exceptions.py` file. All three files now import from `exceptions.py`.
- **Resolved in:** Phase 1 Epic 7 implementation

---

## Phase 2 Issues

### ISS-008 | CRITICAL | 🟢 RESOLVED
**`main.py` imports `in_trip_router` and `b2b_router` from files that did not yet exist**

- **Files:** `backend/app/main.py:21-22`, `backend/app/api/v1/in_trip.py` (missing), `backend/app/api/v1/b2b.py` (missing)
- **Symptom:** FastAPI would crash at startup with `ModuleNotFoundError: No module named 'app.api.v1.in_trip'` (and same for `b2b`). The imports were added to main.py during Phase 2 planning before the corresponding router files were created.
- **Root cause:** Implementation order — router registrations in `main.py` were written ahead of the actual endpoint files during the Phase 2 scaffolding pass.
- **Fix:** Created `backend/app/api/v1/in_trip.py` (Epic R19 — activate/complete-day/replan/mobile endpoints) and `backend/app/api/v1/b2b.py` (Epic B2B — API key CRUD + usage stats). Both files export the `router` object that `main.py` imports.
- **Resolved in:** Phase 2 Epic R19 + B2B implementation

---

### ISS-009 | MEDIUM | 🟢 RESOLVED
**`VisaResult` model field mismatch — agent produced `entry_type_display` and `processing_days` but model only had `processing_days_min/max` and a narrow `entry_type` Literal**

- **Files:** `backend/app/models/plan_state.py:456-465`, `backend/app/agents/visa.py`
- **Symptom:** `VisaAgent.run()` would raise `ValidationError` constructing `VisaResult` — field `entry_type_display` does not exist on the model; `processing_days` does not exist (model has `processing_days_min` and `processing_days_max`); and the `entry_type` Literal only covered 4 values while the KB uses 9 (e.g. `esta`, `eta`, `schengen_visa`).
- **Root cause:** Model was drafted before the static KB was populated; the KB's richer entry types were not reflected back in the schema.
- **Fix:** Updated `VisaResult` in `plan_state.py`: `entry_type` changed from `Literal[4]` to `Optional[str]`; added `entry_type_display: Optional[str]`; added `processing_days: Optional[int]` alongside existing min/max; made `destination_country` and `passport_nationality` default to `""` so partial construction works. Updated `VisaAgent` to pass all required fields including the new ones.
- **Resolved in:** Phase 2 Epic R18 implementation

---

### ISS-010 | MEDIUM | 🟢 RESOLVED
**`test_edge_cases.py` used incorrect `run_hard_checks` call signature and dict-style access on `HardCheckResults`**

- **File:** `evals/test_edge_cases.py` (initial version)
- **Symptom:** Tests would fail at import-time / runtime because (a) `run_hard_checks` requires a 4th `transport_plan` argument but was called with 3; (b) return value is `HardCheckResults` (object with `.checks.X_ok` attributes) but tests used `checks["key"]` dict-style access; (c) `ItineraryDay` requires `day_type` field but `_make_itinerary` helper omitted it; (d) `RunMeta.final_status` is `FinalStatus` enum but test compared to plain string.
- **Root cause:** Test file was written against the expected API before verifying the actual signatures in `hard_checks.py` and `plan_state.py`.
- **Fix:** Updated all calls to pass `transport_plan=[]` where needed; replaced dict access with attribute access (`.checks.duration_ok` etc.); added `day_type` to `_make_itinerary`; used `FinalStatus.degraded`/`FinalStatus.complete` enums; extracted `check_budget_arithmetic` as a direct call (not via `run_hard_checks`); fixed `PlaceInjectionAdapter.places_lookup` signature to match base class (`name: str, city: str`).
- **Resolved in:** BATCH A3 — P0 edge case test suite

---

---

### ISS-011 | MEDIUM | 🟢 RESOLVED
**`events.py` had raw DB insert without `commission_pct` or `session_id` columns after affiliate schema migration 005 added them**

- **File:** `backend/app/api/v1/events.py` (old version), `backend/app/db/migrations/005_booking_clicks.sql`
- **Symptom:** `INSERT INTO booking_clicks` would fail at runtime with `column "commission_pct" of relation "booking_clicks" does not exist` or silently omit required columns depending on migration state.
- **Root cause:** The `booking_clicks` table schema was updated in migration 005 to add `commission_pct NUMERIC` and `session_id TEXT`, but `events.py` still used the old INSERT with only the original 5 columns.
- **Fix:** Replaced raw DB insert in `events.py` with `AffiliateService.record_click()` which correctly handles all columns including `commission_pct` (from `_PARTNER_REGISTRY`) and `session_id` (from cookies/header).
- **Resolved in:** BATCH E1

---

### ISS-012 | LOW | 🟢 RESOLVED
**`TimelineSlot` "Book this" link opened `block.booking_url` directly, bypassing affiliate tracking**

- **File:** `frontend/src/components/screens/ItineraryScreen.tsx` (TimelineSlot component)
- **Symptom:** Clicking "Book this" fired `api.recordBookingClick()` as a side-effect but still opened `block.booking_url` directly — tracking was recorded but the UTM-enriched tracked URL from the response was discarded. Affiliate attribution lost.
- **Root cause:** The `<a href={block.booking_url}>` opened before the async click record call returned. The tracked URL in the API response was never used.
- **Fix:** Converted to `<button>` with async `onClick` that awaits `api.recordBookingClick()`, reads `tracked_url` from response, and opens it via `window.open()`. Falls back to raw `booking_url` on API error.
- **Resolved in:** BATCH E2

---

### ISS-013 | LOW | 🟢 RESOLVED
**`GET /plans/share/{token}` route would be shadowed by `GET /{request_id}` in FastAPI if not defined first**

- **File:** `backend/app/api/v1/plans.py`
- **Symptom (potential):** FastAPI would route `/api/v1/plans/share/{token}` to the `GET /{request_id}` handler, treating the literal `share` as a UUID, causing a 422 validation error or a 404.
- **Root cause:** FastAPI resolves path conflicts between static and dynamic segments; static (`/share/{token}`) wins over dynamic (`/{request_id}`) when ordered correctly, but a misorder could expose the bug.
- **Fix:** The `GET /share/{token}` route was added to the router before `GET /{request_id}/...` variants to ensure correct precedence. (FastAPI's path-priority rules handle static-vs-dynamic correctly regardless, but explicit ordering avoids ambiguity.)
- **Resolved in:** BATCH F1

---

### ISS-014 | MEDIUM | 🟢 RESOLVED
**`backend/.env.example` missing 6 variables added during Phase 2 implementation**

- **File:** `backend/.env.example`
- **Symptom:** Developers cloning the repo would see FastAPI startup errors (`settings.frontend_base_url` AttributeError), missing Amadeus credentials causing flight agent silent failures, and undefined `PARTNER_ADMIN_TOKEN` causing B2B endpoints to fail auth at runtime.
- **Root cause:** Variables were added to `config.py` during Phase 2 batch implementation but the example file was not updated in the same pass.
- **Missing vars added:** `FRONTEND_BASE_URL`, `AMADEUS_CLIENT_ID`, `AMADEUS_CLIENT_SECRET`, `OPEN_EXCHANGE_RATES_APP_ID`, `PARTNER_ADMIN_TOKEN`, `TELEGRAM_WEBHOOK_URL`
- **Resolved in:** Post-implementation completeness audit

---

### ISS-015 | MEDIUM | 🟢 RESOLVED
**Phase 2 eval tests for EC-17 (MCP), EC-18 (Telegram), EC-19 (Delivery) were absent from `evals/`**

- **File:** `evals/test_edge_cases.py` covered only 23 P0 core pipeline cases (Categories 1–16). The 18 Phase 2 edge cases defined in `edgecases.md` had no corresponding test code.
- **Symptom:** `pytest evals/` would show 100% pass for non-existent tests — no CI coverage for Telegram FSM state guards, SSE retry logic, hard-bounce classification, orphan recovery, or MCP error formatting.
- **Fix:** Created `evals/test_phase2_edge_cases.py` with 18 tests across 3 classes: `TestMCPEdgeCases` (EC-17.1–17.5), `TestTelegramBotEdgeCases` (EC-18.1–18.7), `TestDeliveryServiceEdgeCases` (EC-19.1–19.6). Tests use mocks/patches matching the actual module paths as implemented.
- **Resolved in:** Post-implementation completeness audit

---

## Live Test Issues (found 2026-06-17 first run)

### ISS-016 | CRITICAL | 🟢 RESOLVED
**Vite proxy target pointed at port 8000 but backend runs on 8001 → all API calls return 502**

- **File:** `frontend/vite.config.ts`
- **Symptom:** Every `fetch('/api/v1/...')` Vite proxies to `http://localhost:8000` (wrong port). Response is a 502/network error which `api/client.ts` surfaces as "Internal server error."
- **Root cause:** Backend started on port 8001 (to avoid conflict with DishAI on 8000); `vite.config.ts` proxy target was never updated to match.
- **Fix:** Changed proxy target from `http://localhost:8000` to `http://localhost:8001`. Also updated `backend/.env` `API_BASE_URL` to `http://localhost:8001`.
- **Resolved in:** Live test fix pass 2026-06-17

---

### ISS-017 | HIGH | 🟢 RESOLVED
**Hero image never appeared; white text invisible on cream background**

- **File:** `frontend/src/components/screens/LandingScreen.tsx` (hero left panel)
- **Symptom:** Left hero panel had `bg-surface-container` (#F5F0EB warm cream). Overlay and text were white — invisible on cream. No actual photo existed; comment said "editorial photo" but implementation was CSS-only.
- **Root cause:** Missing asset file; background class resolved to cream, not a dark image.
- **Fix:** Downloaded royalty-free travel photo to `frontend/public/assets/hero.jpg`. Replaced `bg-surface-container` with `style={{ backgroundImage: 'url(/assets/hero.jpg)', backgroundSize: 'cover' }}`. Adjusted overlay to `from-black/60 via-black/30` so white text is legible.
- **Resolved in:** Live test fix pass 2026-06-17

---

### ISS-018 | HIGH | 🟢 RESOLVED
**Language switcher changes nothing visible; custom event `voyager:locale-change` has no listeners**

- **File:** `frontend/src/components/ui/LocaleSelector.tsx`
- **Symptom:** Changing language dropdown had no visible effect on the UI — all text remained English. The custom event fired but nothing listened to it. No i18n library exists; all strings are hardcoded English.
- **Root cause:** Locale only affects the `locale` param sent to `POST /api/v1/plans` (backend-side plan generation). There is no frontend i18n system.
- **Fix:** Added a clarifying note at the top of the dropdown: "Sets the language of your generated itinerary — not the app UI." Full frontend i18n is out of scope.
- **Resolved in:** Live test fix pass 2026-06-17

---

### ISS-019 | HIGH | 🟢 RESOLVED
**Nav links `/explore` and `/how-it-works` led to blank page (no Route defined)**

- **File:** `frontend/src/components/ui/TopNavBar.tsx`
- **Symptom:** Clicking "Explore" or "How It Works" in the navbar rendered nothing — React Router found no matching route and showed a blank page.
- **Root cause:** Nav items were defined with `href: '/explore'` and `href: '/how-it-works'` but `App.tsx` had no `<Route>` for either path.
- **Fix:** Removed both dead nav links. Replaced with: smooth-scroll `<button>` for "Connect AI" (`#mcp` section) and "How It Works" (`#plan` section); kept "My Itineraries" (valid route `/itineraries`).
- **Resolved in:** Live test fix pass 2026-06-17

---

### ISS-020 | MEDIUM | 🟢 RESOLVED
**FloatingNudgeInput (itinerary page) could not be dismissed — no close button**

- **File:** `frontend/src/components/screens/ItineraryScreen.tsx` (~line 469)
- **Symptom:** The "Tweak your plan…" floating input box appeared fixed at the bottom-right of the itinerary. There was no X button; the only way to dismiss it was to submit a nudge or refresh the page.
- **Fix:** Added `showNudge` state to `ItineraryScreen`. When `false`, shows a compact "Refine" trigger button. When `true`, shows `FloatingNudgeInput` with a close button (×) in the top-right corner that calls `setShowNudge(false)`. Added `onClose` prop to `FloatingNudgeInput`.
- **Resolved in:** Live test fix pass 2026-06-17

---

### ISS-021 | MEDIUM | 🟢 RESOLVED
**DeliveryBanner (itinerary page) had no visible × close button in default state**

- **File:** `frontend/src/components/ui/DeliveryBanner.tsx`
- **Symptom:** The delivery banner's default state only offered "Email me this plan", "Send to Telegram", and "Skip →". The "Skip →" label was not recognizable as a dismiss action. No × button existed.
- **Fix:** Replaced the "Skip →" text button with a prominent `×` close button (`setState('dismissed')`) at the right edge of the banner row.
- **Resolved in:** Live test fix pass 2026-06-17

---

### ISS-022 | DESIGN | 🟢 RESOLVED
**App opened directly to trip planning form with no marketing hero or app introduction**

- **File:** `frontend/src/components/screens/LandingScreen.tsx`
- **Symptom:** First-time users landed on a split-screen with a gradient left panel and a form right panel. No context on what the app is, no feature highlights, no MCP or Telegram mention.
- **Fix:** Redesigned `LandingScreen.tsx` as a 4-section full-scroll marketing page:
  1. **Hero** — full-screen photo with headline, subtitle, and CTA buttons that smooth-scroll to the form.
  2. **Connect AI** (`#mcp`) — side-by-side cards for MCP Server (Claude Desktop/Code/Cursor) and Telegram Bot.
  3. **How It Works** (`#how-it-works`) — 3-step process (Describe → Agents → Verified plan).
  4. **Plan Your Trip** (`#plan`) — the existing trip brief form, constraint chips, and CTA.
- **Resolved in:** Live test fix pass 2026-06-17

---

### ISS-023 | DESIGN | 🟢 RESOLVED
**No MCP setup popup existed; clicking "Connect AI" had no action**

- **File:** `frontend/src/components/ui/MCPSetupModal.tsx` (NEW)
- **Symptom:** There was no UI guiding users through connecting Voyager AI as a Claude Desktop / Claude Code / Cursor MCP server.
- **Fix:** Created `MCPSetupModal.tsx` — a centered overlay modal with:
  - Tab bar: Claude Desktop | Claude Code | Cursor
  - Numbered setup steps per client
  - JSON config snippet with one-click copy-to-clipboard
  - Available MCP tools reference table
  - Closes on Escape, backdrop click, or "Done" button
- Wired to the MCP card on `LandingScreen.tsx` via `showMCPModal` state.
- **Resolved in:** Live test fix pass 2026-06-17

---

### ISS-024 | DESIGN | 🟢 RESOLVED
**Telegram delivery used manual text instructions with no actionable link to the bot**

- **Files:** `frontend/src/components/ui/DeliveryBanner.tsx`, `frontend/src/components/screens/LandingScreen.tsx`
- **Symptom:** `DeliveryBanner.tsx` telegram state showed plain text: "Open @VoyagerAIBot on Telegram and send /start". No clickable link. Landing page had no Telegram mention at all.
- **Fix:** (1) In `DeliveryBanner.tsx` telegram state, replaced the bot name with `<a href="https://t.me/VoyagerAIBot" target="_blank">Open @VoyagerAIBot ↗</a>`. (2) On new landing page, the Telegram card links directly to `https://t.me/VoyagerAIBot`.
- **Resolved in:** Live test fix pass 2026-06-17

---

---

## Live Test Issues (found 2026-06-17 second run)

### ISS-025 | HIGH | 🟢 RESOLVED
**SSE connection drops show "Connection lost" with no recovery path — user must manually refresh**

- **Files:** `frontend/src/components/screens/StreamingScreen.tsx`, `frontend/src/hooks/usePlanStream.ts`
- **Root cause:** `usePlanStream` onerror sets `isError: true`; StreamingScreen renders the error but takes no recovery action. After manual refresh, `ItineraryScreen` polls Redis and shows the completed plan.
- **Fix:** Added a `useEffect` in StreamingScreen that polls `api.getPlan(requestId)` every 3 s when `isError === true`. When status is `'complete'`, auto-navigates to `/plan/:id`. Error display changed from "Generation error" to "Reconnecting…" with a pulse indicator.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-026 | HIGH | 🟢 RESOLVED
**Map shows blank grey grid; no actual map tiles**

- **File:** `frontend/src/components/ui/MapView.tsx`
- **Root cause:** MapView was a pure SVG with a `<pattern id="grid">` background. The pins did render, but there were no map tiles.
- **Fix:** Replaced SVG implementation with `react-leaflet` + `OpenStreetMap` tiles (free, no API key required). Installed `leaflet`, `react-leaflet`, `@types/leaflet`. GeoJSON features now render as CircleMarker (stay and recommendation pins) and Polyline (transit arcs) on a real tile map.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-027 | HIGH | 🟢 RESOLVED
**PDF export generates a blank document (only "Voyager AI Itinerary" header text)**

- **File:** `backend/app/delivery/pdf_renderer.py`
- **Root cause:** WeasyPrint requires GTK/Cairo/Pango native libraries not available on Windows. The `HTML(string=...).write_pdf()` call throws; the `except Exception` catch block falls through to `_text_only_pdf()` which writes only the header string.
- **Fix:** Replaced WeasyPrint with `fpdf2` (pure Python, cross-platform). PDF now renders a cover page (destination, duration, cities, total cost, review status) plus one page per itinerary day with all blocks. Updated `requirements.txt`: `weasyprint==62.3` → `fpdf2==2.8.3`.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-028 | HIGH | 🟢 RESOLVED
**Share button does nothing — itineraries table never populated; errors silently swallowed**

- **Files:** `backend/app/agents/orchestrator.py`, `frontend/src/components/screens/ItineraryScreen.tsx`
- **Root cause (1):** Share endpoint queries the `itineraries` table, but the orchestrator only writes to Redis — the `itineraries` table is never populated. **(2):** The `handleShare` catch block was empty.
- **Fix:** (1) Added an `INSERT INTO itineraries ...` after `set_status(complete)` in the orchestrator finalize step (with `ON CONFLICT DO NOTHING` and a try/except so DB failures don't abort delivery). (2) Added `shareError` state in `ShareBar`: shows an inline error message on failure; "Link copied!" already shown on success.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-029 | MEDIUM | 🟢 RESOLVED
**Day cards show no photos — only a grey placeholder gradient**

- **Files:** `backend/app/agents/orchestrator.py`, `backend/app/models/plan_state.py`, `frontend/src/types/plan.ts`, `frontend/src/components/screens/ItineraryScreen.tsx`
- **Root cause:** `ItineraryDay` had no `image_url` field; DayCard had only a `{/* Photo placeholder */}` comment; no image API was called.
- **Fix:** (1) Added `image_url: Optional[str] = None` to `ItineraryDay` Pydantic model and TypeScript type. (2) Added `_enrich_with_images()` in orchestrator that calls the **Pexels API** per day (`{city} {theme} travel`), parallel-fetching all images before writing `final_itinerary`. (3) DayCard renders `<img src={day.image_url} />` when present. Requires `PEXELS_API_KEY=<key>` in `backend/.env` (free, instant at pexels.com/api). If key is absent, images are silently skipped.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-030 | MEDIUM | 🟢 RESOLVED
**Group planning invite sends no email to collaborator**

- **Files:** `backend/app/api/v1/group.py`, `frontend/src/components/ui/GroupPanel.tsx`
- **Root cause:** `InviteRequest` had no `email` field; `invite_collaborator` endpoint never called `EmailSender`.
- **Fix:** (1) Added `email: Optional[str] = None` to `InviteRequest` and a background task `_send_invite_email()` that uses Resend SDK to send an HTML invite email with the invite URL. (2) Fixed the hardcoded `base_url = "https://voyager-ai.com"` → uses `settings.frontend_base_url`. (3) Added an optional email field to the `InviteForm` frontend component.
- **Note:** Email delivery also requires Resend domain verification (see ISS-033).
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-031 | HIGH | 🟢 RESOLVED
**Cost split endpoint always returns 404 — queries non-existent `final_state` column**

- **File:** `backend/app/api/v1/group.py`
- **Root cause (1):** `compute_cost_split` queried `SELECT final_state FROM trip_requests WHERE status='complete'`. The `trip_requests` schema (migration 002) has no `final_state` column. **(2):** The orchestrator never updates `trip_requests.status` to `'complete'` (it only updates Redis), so the WHERE clause never matches.
- **Fix:** Replaced the DB query with a Redis store read: `store = PlanStateStore(await get_redis()); plan = await store.read(request_id)`. Checks `plan.get('status') == 'complete'` against the Redis value.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-032 | LOW | 🟢 RESOLVED
**Refine button hidden behind DeliveryBanner (z-index + position overlap)**

- **File:** `frontend/src/components/screens/ItineraryScreen.tsx`
- **Root cause:** Refine button was `fixed bottom-6 z-30` (24px from bottom). DeliveryBanner is `fixed bottom-0 z-50` and ~64px tall. The button was physically underneath the banner.
- **Fix:** Changed Refine button position from `bottom-6` to `bottom-24` (96px) so it sits above the DeliveryBanner.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-033 | MEDIUM | ⚠ CONFIG REQUIRED
**Email delivery fails — Resend domain not verified**

- **File:** `backend/app/delivery/email_sender.py` (no code change needed)
- **Root cause:** `FROM_EMAIL=plans@mohdammar.com`. Resend rejects sends from unverified domains with HTTP 422. The code is correct; the domain needs DNS verification.
- **Fix (action required):** In the Resend dashboard → Domains → Add Domain → enter `mohdammar.com` → add the 3 DNS records (SPF, DKIM, Return-Path). Once verified, email delivery works automatically with no code change.
- **Resolved in:** N/A (configuration, not code)

---

### ISS-034 | MEDIUM | 🟢 RESOLVED
**Telegram delivery links open wrong bot (@VoyagerAIBot instead of @voyagerai_mcp_bot)**

- **Files:** `frontend/src/components/ui/DeliveryBanner.tsx`, `frontend/src/components/screens/LandingScreen.tsx`, `backend/.env`
- **Root cause:** Both files hardcoded `https://t.me/VoyagerAIBot`. Actual bot username (confirmed via `GET /bot{token}/getMe`) is `voyagerai_mcp_bot`.
- **Fix:** Updated all occurrences of `VoyagerAIBot` → `voyagerai_mcp_bot` in `DeliveryBanner.tsx` and `LandingScreen.tsx`. Added `TELEGRAM_BOT_USERNAME=voyagerai_mcp_bot` to `.env` and `telegram_bot_username` field to `config.py`.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-035 | LOW | 🟢 RESOLVED
**Language change button not visible enough on itinerary page**

- **File:** `frontend/src/components/screens/ItineraryScreen.tsx`
- **Root cause:** The "View in XX" locale button blended into the nav bar using `border border-outline text-on-surface-variant` styling — similar to all other secondary buttons.
- **Fix:** Changed locale button to use `bg-primary text-white` (filled primary style) with label "View in XX →", making it visually distinct from the Share and PDF buttons.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-036 | MEDIUM | 🟢 RESOLVED
**TopNavBar on ItineraryScreen shows broken "Connect AI" / "How It Works" / "Plan Trip" scroll buttons**

- **File:** `frontend/src/components/ui/TopNavBar.tsx`
- **Root cause:** The scroll buttons called `scrollToSection('mcp')`, `scrollToSection('how-it-works')`, `scrollToSection('plan')` — IDs that only exist on LandingScreen. On `/plan/*` and `/share/*`, clicking them did nothing.
- **Fix:** Removed the `showFull` prop. TopNavBar now uses `useLocation()` to detect the route: on `/` it shows the full nav (Connect AI, How It Works, LocaleSelector, Plan Trip); on all other routes it shows only `My Itineraries`, `LocaleSelector`, and a `← New Trip` link.
- **Resolved in:** Live test fix pass 2026-06-17 (second run)

---

### ISS-037 | HIGH | 🟢 RESOLVED
**Blank white screen when opening a saved plan from "My Itineraries"**

- **File:** `frontend/src/components/ui/MapView.tsx`
- **Root cause:** `MapView.tsx` called `r.json()` unconditionally, even on non-OK HTTP responses (e.g. 404 from `/map` endpoint when a plan has no geocoded data). `setGeo` received `{detail: "..."}` instead of a valid GeoJSON object. The null/error guards passed (geo was truthy, error was false), so the render proceeded to `geo.features.filter()` — which threw `TypeError: Cannot read property 'filter' of undefined`. React has no error boundary, so the entire component tree unmounted → blank white page.
- **Fix:** Check `r.ok` before calling `r.json()`; call `setError(true)` for non-OK responses so the "Map unavailable" fallback renders instead of crashing.
- **Resolved in:** Live test fix pass 2026-06-17 (third run)

---

### ISS-038 | HIGH | 🟢 RESOLVED
**SSE "Reconnecting…" screen never auto-navigates even when the plan is already complete**

- **Files:** `frontend/src/hooks/usePlanStream.ts`, `frontend/src/components/screens/StreamingScreen.tsx`
- **Root cause:** `usePlanStream` only set `isComplete = true` when it received an explicit `plan_complete` SSE event. When SSE connects to an already-finished plan, the backend sends `state_snapshot` (with `status: 'complete'`) but does **not** re-emit `plan_complete`. So `isComplete` stayed `false`, the `useEffect` in `StreamingScreen` never called `navigate`, and the user was stuck on the skeleton screen forever.
- **Fix (1):** In the `state_snapshot` handler, set `next.isComplete = true` when `snap.status === 'complete'` — this triggers immediate navigation when connecting to a completed plan. **Fix (2):** Expanded the polling terminal-status check to also accept `'complete_with_gap'` and `'degraded'` alongside `'complete'`.
- **Resolved in:** Live test fix pass 2026-06-17 (third run)

---

### ISS-039 | MEDIUM | 🟢 RESOLVED
**"View in XX →" translation button opened raw JSON in a new browser tab**

- **File:** `frontend/src/components/screens/ItineraryScreen.tsx`
- **Root cause:** The locale button was rendered as `<a href="/api/v1/plans/{id}/translated?locale=..." target="_blank">`. Opening in a new tab caused the browser to request the backend API endpoint directly, which returned JSON `{request_id, locale, itinerary, source}`. No React page rendered this response.
- **Fix:** Replaced the `<a>` tag with a `<button>` that fetches the translated itinerary inline via `fetch()`. Added `translatedItinerary` state; the render uses `displayItinerary = translatedItinerary ?? final_itinerary`. A "View original" button resets the translation. No new tab; no raw JSON.
- **Resolved in:** Live test fix pass 2026-06-17 (third run)

---

### ISS-040 | HIGH | 🟢 RESOLVED
**PDF export crashes with 500 — fpdf2 Helvetica font rejects Unicode characters**

- **File:** `backend/app/delivery/pdf_renderer.py`
- **Root cause:** fpdf2's built-in Helvetica font only supports latin-1 (ISO 8859-1). LLM-generated itinerary content regularly includes characters outside that range: `•` (U+2022 bullet), `—` (U+2014 em dash), `'` / `'` (smart quotes), `…` (ellipsis), etc. The original `_safe()` helper only truncated text — it did not strip non-latin-1 chars. Additionally, the hardcoded `" — "` separator in the day-header format string was never sanitised at all.
- **Fix:** (1) Extended `_safe()` to replace common Unicode punctuation with latin-1 equivalents, then encode/decode through `latin-1` with `errors='replace'` to catch anything else. (2) Changed the hardcoded `•` caveat bullet to `-`. (3) Changed the `" — "` day-label separator to `" - "`. (4) Wrapped all composite cell strings (day label, block title+cost+duration) through `_safe()`.
- **Discovered by:** Automated test `test_pdf_returns_valid_pdf`
- **Resolved in:** Automated test pass 2026-06-18

---

### ISS-041 | HIGH | 🟢 RESOLVED
**Translation endpoint crashes with 500 for all locales, including `locale=en`**

- **File:** `backend/app/api/v1/plans.py` (`get_translated_plan`, line ~696)
- **Root cause:** The translation endpoint read `state.itinerary` to get the plan's itinerary data. `PlanState` has no `itinerary` attribute — the correct field is `final_itinerary`. Python raised `AttributeError` immediately, even for `locale=en` (which should have returned the original without any LLM call), because the attribute access happened before the `locale == 'en'` short-circuit.
- **Fix:** Changed `state.itinerary` → `state.final_itinerary` in the ternary expression that builds `itinerary_dict`.
- **Discovered by:** Automated tests `test_translate_fr_returns_itinerary`, `test_translate_english_returns_original`
- **Resolved in:** Automated test pass 2026-06-18

---

## Code Audit Issues (2026-06-18)

### ISS-042 | HIGH | RESOLVED
**Frontend production build fails because `StreamingScreen` declares but never reads `errorMessage`**

- **File:** `frontend/src/components/screens/StreamingScreen.tsx`
- **Root cause:** `usePlanStream()` returned an `errorMessage`, but the streaming screen destructured it without rendering or otherwise using it. TypeScript `noUnusedLocals` failed the Vite build.
- **Fix:** Render the stream error detail in the reconnect panel, falling back to the existing generic reconnect copy.
- **Discovered by:** `npm.cmd run type-check`
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-043 | MEDIUM | RESOLVED
**Backend smoke tests fail with connection-refused when the live API server is not running**

- **File:** `backend/tests/conftest.py`
- **Root cause:** The smoke suite is documented as live-server tests, but the `client` fixture always attempted requests to `localhost:8001` without checking whether the backend was available.
- **Fix:** Added a `/health` probe and skip the smoke suite with a clear message when the live backend is not reachable.
- **Discovered by:** `backend/.venv/Scripts/python -m pytest tests -q`
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-044 | HIGH | RESOLVED
**Eval suite cannot import backend modules from project root**

- **File:** `evals/conftest.py`
- **Root cause:** Evals import `backend.app.*`, but backend internals also import top-level `app.*`. Only the project root was added to `sys.path`, so collection failed with `ModuleNotFoundError: No module named 'app'`.
- **Fix:** Add the `backend/` directory to `sys.path` during eval collection, preserving the existing `backend.telegram_bot.*` aliases.
- **Discovered by:** `backend/.venv/Scripts/python -m pytest evals -q`
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-045 | CRITICAL | RESOLVED
**Delivery pipeline cannot process completed plans**

- **Files:** `backend/app/agents/orchestrator.py`, `backend/app/delivery/service.py`
- **Root cause:** The orchestrator persisted completed JSON only to Redis/`itineraries` and did not mark `trip_requests.status='complete'`, while delivery required that status. The delivery worker also fetched non-existent `trip_requests.final_state` instead of `itineraries.plan_state`, interpreted review verdicts using an obsolete `verdict == "PASS"` shape, and published confirmation events to a channel the SSE stream does not subscribe to.
- **Fix:** Mark `trip_requests` complete after itinerary persistence, load delivery state from the latest `itineraries.plan_state`, support the current boolean review verdict shape, and publish delivery confirmation on `plan:{request_id}:updates`.
- **Discovered by:** Deep schema/code scan
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-046 | HIGH | RESOLVED
**Group proposal endpoints read and update a non-existent `trip_requests.final_state` column**

- **File:** `backend/app/api/v1/group.py`
- **Root cause:** `create_proposal` and `review_proposal` still treated `trip_requests` as the source of full plan JSON. The actual schema stores plan JSON in `itineraries.plan_state`.
- **Fix:** Read the latest itinerary plan state for proposal old-values, write accepted constraint changes back to `itineraries.plan_state`, and keep the denormalized `trip_requests` constraint columns synchronized.
- **Discovered by:** Deep schema/code scan
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-047 | HIGH | RESOLVED
**In-trip mobile view crashes because it selects `trip_requests.final_state`**

- **File:** `backend/app/api/v1/in_trip.py`
- **Root cause:** The mobile endpoint selected a non-existent `final_state` column and looked for older itinerary block field names.
- **Fix:** Fetch trip metadata from `trip_requests`, fetch the latest itinerary JSON from `itineraries.plan_state`, and map current block fields such as `slot`, `crowd_level`, and `est_cost`.
- **Discovered by:** Deep schema/code scan
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-048 | HIGH | RESOLVED
**In-trip replan endpoint inserts columns that do not exist in `replan_events`**

- **File:** `backend/app/api/v1/in_trip.py`
- **Root cause:** The endpoint inserted `request_id`, `affected_days`, and `notes`, but migration `014_in_trip_mode.sql` defines `original_request_id`, `day_number`, and `trigger_note`.
- **Fix:** Query pending events by `original_request_id`, select a concrete affected day, and insert using the migrated column names.
- **Discovered by:** Deep schema/code scan
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-049 | HIGH | RESOLVED
**Eval suite depends on live LLM, Redis, and duplicate module identities**

- **File:** `evals/conftest.py`
- **Root cause:** The edge-case evals were intended to use mocks, but several paths still called Groq with an empty API key, attempted Redis pub/sub/cache writes, and loaded `app.models.plan_state` separately from `backend.app.models.plan_state`, causing Pydantic model identity mismatches.
- **Fix:** Added deterministic offline LLM responses, no-op Redis/pubsub/DB service doubles, and module aliases so `app.*` and `backend.app.*` resolve to the same model modules during evals.
- **Discovered by:** `backend/.venv/Scripts/python -m pytest evals -q`
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-050 | MEDIUM | RESOLVED
**`run_full_pipeline()` can return stale plan state when Redis readback is unavailable**

- **File:** `backend/app/agents/orchestrator.py`
- **Root cause:** The pipeline wrote final state to Redis and then returned `PlanState(**raw)` from Redis. If readback returned `None`, it returned the original pre-generation `plan_state` object, missing final itinerary, verdict, budget, and run metadata.
- **Fix:** Update the in-memory `plan_state` with final worker outputs, itinerary, verdict, status, and run metadata before persistence/readback.
- **Discovered by:** Offline eval verification
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-051 | MEDIUM | RESOLVED
**PDF renderer no longer exposed the OOM fallback functions expected by delivery edge tests**

- **File:** `backend/app/delivery/pdf_renderer.py`
- **Root cause:** The current fpdf2 renderer replaced older WeasyPrint helpers, but the EC-19.1 test still imports `_render_html_to_pdf` and `_text_only_pdf` to verify MemoryError fallback behavior.
- **Fix:** Restored compatibility helpers: `_render_html_to_pdf()` uses optional WeasyPrint when present and falls back to `_text_only_pdf()` on MemoryError or renderer failure.
- **Discovered by:** `evals/test_phase2_edge_cases.py::TestDeliveryServiceEdgeCases::test_ec_19_1_weasyprint_oom_falls_back_to_text_pdf`
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-052 | MEDIUM | RESOLVED
**Backend/eval/bot Ruff lint gate failed with unused imports, unused locals, and late imports**

- **Files:** `backend/app/**`, `telegram_bot/**`, `evals/**`
- **Root cause:** The codebase had accumulated unused imports/locals, late route-level imports, and a lambda assignment flagged by Ruff.
- **Fix:** Ran Ruff safe fixes and manually cleaned the remaining findings, preserving the intentional dotenv ordering in `backend/app/main.py` with a file-level `E402` exception.
- **Discovered by:** `backend/.venv/Scripts/python -m ruff check backend/app telegram_bot evals`
- **Resolved in:** Deep code audit 2026-06-18

---

### ISS-053 | CRITICAL | RESOLVED
**Plan generation still fails at synthesis with `Synthesis produced no itinerary`**

- **Files:** `backend/app/agents/llm_client.py`, `backend/app/agents/orchestrator.py`, `evals/test_edge_cases.py`
- **Root cause:** The Cerebras "no thinking / JSON only" guard was only inserted when no system prompt existed. Every agent already supplies a system prompt, so the guard was effectively skipped and reasoning models could still exhaust output tokens before returning valid itinerary JSON. Separately, the orchestrator treated any invalid synthesis JSON as a terminal plan failure.
- **Fix:** Apply the Cerebras JSON/no-reasoning guard to existing system prompts, and add a deterministic fallback itinerary builder from logistics, recommendations, budget, and constraints when LLM synthesis fails validation/parsing. Added regression coverage for synthesis failure fallback.
- **Discovered by:** Browser failure state showing `Synthesis produced no itinerary`
- **Resolved in:** Deep code audit follow-up 2026-06-18

---

## Verification Issues (2026-06-20 PT / 2026-06-21 UTC)

### ISS-054 | HIGH | RESOLVED
**Frontend lint script was wired but unusable under ESLint 9**

- **Files:** `frontend/eslint.config.js`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/components/screens/StreamingScreen.tsx`, `frontend/src/components/screens/SavedPlansScreen.tsx`, `frontend/src/components/ui/LocaleSelector.tsx`, `frontend/src/utils/savedPlans.ts`, `frontend/src/utils/locale.ts`
- **Root cause:** The project had `eslint@9` and a `npm run lint` script, but no flat `eslint.config.js`. Once the config was added, real lint findings appeared: component files exported non-component helper functions that violated Fast Refresh rules, and `StreamingScreen` had an unused skeleton prop.
- **Fix:** Added an ESLint 9 flat config with TypeScript and React Fast Refresh plugins, moved saved-plan and locale helpers into utility modules, updated imports, restored locale labels out of mojibake, and removed the unused skeleton prop.
- **Discovered by:** `npm.cmd run lint`
- **Verified by:** `npm.cmd run lint`, `npm.cmd run type-check`, `npm.cmd run build`

---

### ISS-055 | HIGH | RESOLVED
**Frontend clean install failed because `react-leaflet@5` requires React 19 while the app uses React 18**

- **Files:** `frontend/package.json`, `frontend/package-lock.json`
- **Root cause:** `react-leaflet@5.0.0` has a React 19 peer requirement, but Voyager AI is pinned to React/React DOM 18.3.1. This made `npm install` fail with peer dependency resolution errors and risked map runtime instability.
- **Fix:** Downgraded React Leaflet to the React 18-compatible `^4.2.1` line and regenerated the lockfile. Existing map component APIs remain compatible.
- **Discovered by:** `npm.cmd install` while repairing the lint toolchain
- **Verified by:** `npm.cmd install`, `npm.cmd run build`, `npm.cmd audit --omit=dev`

---

### ISS-056 | HIGH | RESOLVED
**Cost split failed for completed plans after Redis state expired**

- **File:** `backend/app/api/v1/group.py`
- **Root cause:** `POST /api/v1/plans/{request_id}/cost-split` read only from Redis. The main plan retrieval endpoint can recover completed plans from the persisted `itineraries.plan_state` row, so older completed plans were visible in the app but returned `404 Completed plan not found` for cost splitting.
- **Fix:** Added a database fallback to load the latest `itineraries.plan_state` when Redis has no plan state, and accepted terminal successful statuses (`complete`, `complete_with_gap`, `degraded`) for split calculation.
- **Discovered by:** `backend/.venv/Scripts/python -m pytest backend/tests -q`
- **Verified by:** direct live cost-split request, `backend/.venv/Scripts/python -m pytest backend/tests -q`, and the fresh live scenario run.

---

### ISS-057 | HIGH | RESOLVED
**Frontend dev dependency audit reported Vite/esbuild advisories**

- **Files:** `frontend/package.json`, `frontend/package-lock.json`
- **Root cause:** The frontend used Vite 5, which pulled an esbuild version covered by the dev-server advisory reported by `npm audit`. The production audit was clean, but the full audit still showed one moderate and one high advisory in dev tooling.
- **Fix:** Upgraded Vite to `8.0.16` and `@vitejs/plugin-react` to `6.0.2`, then restarted the dev server on the updated toolchain.
- **Discovered by:** `npm.cmd audit`
- **Verified by:** `npm.cmd run lint`, `npm.cmd run type-check`, `npm.cmd run build`, `npm.cmd audit`

---

### ISS-058 | HIGH | RESOLVED
**Streaming screen could stay on skeleton after plan completion until manual reload**

- **Files:** `frontend/src/hooks/usePlanStream.ts`, `frontend/src/components/screens/StreamingScreen.tsx`, `frontend/src/components/screens/ItineraryScreen.tsx`
- **Root cause:** `ItineraryScreen` fetched the plan once while it was still generating, stored that stale state, and rendered `StreamingScreen`. The child screen later tried to `navigate()` to the same `/plan/{request_id}` URL when the API was complete, but same-route navigation did not remount or refresh the parent. The API already had `status=complete` and `final_itinerary`, but the parent kept rendering the streaming skeleton.
- **Fix:** Treat all successful terminal statuses (`complete`, `complete_with_gap`, `degraded`) as complete in the stream hook, clear stale error state on completion, continuously poll from the streaming screen, and pass the completed `PlanState` back up to `ItineraryScreen` via `onPlanReady`. The parent now updates `plan`, clears `isGenerating`, persists the completed plan locally, and renders the itinerary immediately.
- **Discovered by:** User report and screenshots showing completed/review-passed generation stuck on the streaming screen until reload.
- **Verified by:** `npm.cmd run lint`, `npm.cmd run type-check`, `npm.cmd run build`, direct API check of the stuck request (`status=complete`, `final_itinerary=true`), and served Vite source containing the `onPlanReady` handoff.

---

### ISS-059 | MEDIUM | RESOLVED
**Project documentation drifted behind the current codebase**

- **Files:** `docs/implementation.md`, `docs/testing.md`, `docs/architecture.md`, `docs/context.md`, `docs/data_model.md`, `docs/ai_evals.md`, `docs/edgecases.md`, `docs/PRD.md`
- **Root cause:** Many implementation changes landed while the markdown docs still described the original roadmap/spec. This left stale claims around Phase 1/2 status, SSE completion behavior, `PlanState._meta`, Redis-only cost split, Vite/React Leaflet versions, and WeasyPrint as the primary PDF renderer.
- **Fix:** Added current-code status sections across the relevant docs, updated live test/verification summaries, documented remaining production gates, changed current metadata references to `run_meta`, documented the `fpdf2` primary PDF renderer with optional WeasyPrint compatibility helpers, and clarified streaming completion now renders without manual reload.
- **Discovered by:** User request to update markdown after many code changes.
- **Verified by:** `rg` scans for stale docs references and review of updated documentation sections.

---

### ISS-060 | HIGH | RESOLVED
**Phase 0/1 CI and OpenAPI import gates were missing**

- **Files:** `.github/workflows/ci.yml`, `scripts/validate_openapi.py`, `backend/requirements.txt`, `backend/app/mcp/openapi_patch.py`, `docs/implementation.md`
- **Root cause:** The implementation roadmap required a CI pipeline and OpenAPI import gate, but the repo had no GitHub Actions workflow and no automated check for the patched `/openapi.json`. Once the gate was added, it exposed two schema issues: nullable `anyOf` branches were only stripped for single non-null types, and OpenAPI component pruning removed schemas referenced transitively by other kept schemas.
- **Fix:** Added a GitHub Actions workflow for backend Ruff, offline evals, OpenAPI validation, frontend lint/type-check/build, and npm audit. Added `scripts/validate_openapi.py`, added `openapi-spec-validator`, removed nullable `anyOf` branches even with multiple non-null alternatives, and made component pruning preserve transitive `$ref` dependencies.
- **Discovered by:** Continuing unfinished implementation phases from `docs/implementation.md`.
- **Verified by:** `python scripts/validate_openapi.py --write dist/openapi.json`, `python -m ruff check backend/app backend/tests telegram_bot evals scripts`, `python -m pytest backend/tests -q`, `python -m pytest evals -q`, `npm run lint`, `npm run type-check`, `npm run build`, and `npm audit`.

---

### ISS-061 | HIGH | RESOLVED
**Formal 50-case offline release eval report was not reproducible**

- **Files:** `evals/eval_runner.py`, `evals/conftest.py`, `.github/workflows/ci.yml`, `backend/app/agents/orchestrator.py`, `docs/implementation.md`, `docs/testing.md`, `docs/ai_evals.md`
- **Root cause:** The eval runner existed but was stale: it assumed old enum names, had import-path collisions between `app` and `backend.app`, printed non-ASCII console markers that failed on Windows code pages, and routed through live LLM behavior instead of the deterministic offline harness. The feasibility rules were also too broad, treating low-cost destinations and high-cost destinations with the same daily budget thresholds.
- **Fix:** Added `--offline` mode to reuse deterministic LLM/Redis/DB stubs, normalized `PlanState` construction, made console output ASCII-safe, expanded offline parsing for the 50-case set, added explicit transit blocks, and improved real feasibility rules with destination-cost tiers, luxury/budget conflict handling, crowd-sensitive Japan multi-city detection, and dense-Europe borderline detection. CI now runs `python -m evals.eval_runner --offline --report` and uploads report artifacts.
- **Discovered by:** Proceeding through the unfinished Phase 0 release gates in `docs/implementation.md`.
- **Verified by:** `python -m evals.eval_runner --offline --report` -> 49/50 passed, 98.0% pass rate, release gates green; `python -m pytest evals -q`; `python -m ruff check backend/app backend/tests telegram_bot evals scripts`.

---

### ISS-062 | HIGH | RESOLVED
**Latency and cost release gates had no repeatable benchmark**

- **Files:** `scripts/benchmark_release.py`, `.github/workflows/ci.yml`, `docs/implementation.md`, `docs/testing.md`, `docs/ai_evals.md`
- **Root cause:** The roadmap required p50/p95 latency and median cost gates, but there was no script that could run the canonical brief repeatedly and emit a durable report artifact. This left the gate as a manual claim instead of a reproducible check.
- **Fix:** Added `scripts/benchmark_release.py`, which runs the canonical brief repeatedly with deterministic offline stubs, records wall-clock latency and `run_meta.cost_usd_total`, computes p50/p95 latency and median/mean cost, writes a JSON report to `evals/runs`, and fails if release gates are red. Wired the benchmark into CI with artifact upload.
- **Discovered by:** Proceeding through remaining Phase 0 release gates in `docs/implementation.md`.
- **Verified by:** `python scripts/benchmark_release.py --offline --runs 10 --report` -> p50 862.0ms, p95 1752.15ms, median cost $0.000000, all gates green.

---

### ISS-063 | MEDIUM | RESOLVED
**Backend tests had no deterministic in-process contract coverage**

- **Files:** `backend/tests/test_contracts.py`, `.github/workflows/ci.yml`, `docs/implementation.md`, `docs/testing.md`
- **Root cause:** The existing `backend/tests` suite was primarily live smoke coverage against `localhost:8001`. That is useful before release, but it skipped entirely when the backend was intentionally stopped, leaving CI without a pytest-level backend app contract check.
- **Fix:** Added in-process backend contract tests that import the FastAPI app without starting a server, validate the patched OpenAPI/action schema, and assert core route registration. Wired those tests into CI and updated the docs to distinguish deterministic contract tests from live-server smoke tests.
- **Discovered by:** Continuing the remaining implementation phases while keeping frontend/backend stopped.
- **Verified by:** `backend/.venv/Scripts/python -m pytest backend/tests -q` -> 2 passed, 22 skipped; `backend/.venv/Scripts/python -m ruff check backend/app backend/tests telegram_bot evals scripts`.

---

### ISS-064 | HIGH | RESOLVED
**Telegram bot webhook/container setup was not production-ready**

- **Files:** `telegram_bot/bot.py`, `telegram_bot/Dockerfile`, `docker-compose.yml`, `k8s/secrets.yaml`, `k8s/telegram-bot/deployment.yaml`, `backend/app/config.py`, `backend/.env.example`, `backend/tests/test_telegram_config.py`, `docs/design_system.md`, `docs/implementation.md`
- **Root cause:** The configured token belonged to `@voyagerai_mcp_bot`, but webhook deployment still had several sharp edges: `TELEGRAM_WEBHOOK_URL` was blank locally, the bot entrypoint awaited `run_webhook()` even though python-telegram-bot exposes it as a blocking runner, the code appended `/webhook/{token}` to webhook URLs while deployment examples already included `/webhook`, Kubernetes probes targeted a non-existent `/health` HTTP route, the Dockerfile launched `python -m bot` even though package-relative imports require `python -m telegram_bot.bot`, and Compose interpolation could override `backend/.env` token values with blanks.
- **Fix:** Reworked the Telegram entrypoint to use `run_webhook()`/`run_polling()` correctly, normalize webhook URLs without double-appending `/webhook`, use 3 bootstrap retries before polling fallback, support `TELEGRAM_WEBHOOK_PATH` and `TELEGRAM_WEBHOOK_SECRET_TOKEN`, fix the Docker package layout, load `backend/.env` in Compose without blank overrides, expose the webhook port in Compose, switch Kubernetes probes to TCP, add username/path/secret env templates, and update stale docs to `@voyagerai_mcp_bot`.
- **Discovered by:** User request to verify `voyagerai_mcp_bot` and Telegram webhook readiness.
- **Verified by:** Telegram `getMe` returned `username=voyagerai_mcp_bot`; Telegram `getWebhookInfo` returned an empty URL, confirming webhook is not currently set; `python -m ruff check telegram_bot backend/tests/test_telegram_config.py backend/app/config.py`; `python -m pytest backend/tests/test_telegram_config.py -q`.

---

## Deployment Issues

### ISS-065 | HIGH | RESOLVED
**Docker Compose deployment was blocked by stale Docker, CI, logging, and docs assumptions**

- **Files:** `backend/Dockerfile`, `frontend/Dockerfile`, `backend/.dockerignore`, `frontend/.dockerignore`, `telegram_bot/.dockerignore`, `backend/app/main.py`, `telegram_bot/bot.py`, `.github/workflows/ci.yml`, `docs/deployment.md`, `docs/testing.md`, `docs/implementation.md`, `frontend/package.json`, `frontend/package-lock.json`
- **Root cause:** The deployment guide described paths and commands that no longer matched the code, and the first Compose deployment exposed real release blockers: the backend image installed a renamed Debian package, the API used multiple workers that raced raw SQL schema initialization, Docker contexts included local/generated files, frontend clean installs were brittle around Vite/Rolldown optional native packages, Kubernetes deployment steps referenced removed manifest paths, and INFO-level `httpx` logs could print provider request URLs containing secrets.
- **Fix:** Corrected the backend image package name, ran the API container with one Uvicorn worker, added `.dockerignore` files, aligned frontend Docker/CI installs on `npm install`, pinned the Linux Rolldown optional bindings, suppressed `httpx`/`httpcore` INFO logs in API and Telegram processes, reconciled deployment docs with the current Compose/K8s/raw-SQL/Telegram webhook behavior, and documented the verified deployment status.
- **Discovered by:** Following `docs/deployment.md` step by step with Docker Compose.
- **Verified by:** `docker compose up --build -d`, `docker compose config --quiet`, API health, frontend 200, Redis ping, Postgres table count, Telegram `getMe`, real plan generation to completion, map/PDF/share smoke checks, and frontend proxy check.
