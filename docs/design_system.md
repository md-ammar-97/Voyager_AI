# Design System: AI Travel Planner — Voyager AI
## Adventure Editorial × Constraint Satisfaction Engine

**Version:** 2.0  
**Status:** Authoritative reference for all frontend work  
**Derived from:** PRD v1.0, context.md, ai_evals.md, adventure_editorial/DESIGN.md, Sample_Screens (3 screens + code)

---

## 1. Design Philosophy

### 1.1 The Core Tension

This product solves a hard math problem — budget adherence, constraint satisfaction, crowd avoidance — but it must *feel* like a luxury travel magazine. The design system exists to hold both truths at once: rigorous engine, editorial soul.

**Mental model for every design decision:** "Does this feel like it was printed in Condé Nast Traveller by a spreadsheet that also passed an Olympiad?"

### 1.2 The Three Emotional Beats

Every screen should move the user through:
1. **Informed Wanderlust** — the opening shot of the destination stirs desire
2. **Confident Delegation** — the constraint chips lock in and the agents spin up; the user feels in control
3. **Earned Trust** — the verified itinerary arrives with rationale, sourcing, and the Review Agent's checkmark; the user believes it

### 1.3 Visual Language: Adventure Editorial

- **Modern Minimalism** with **Brutalist** structural undertones
- **No rounded corners** anywhere — 90-degree edges everywhere (except `border-radius: full` for dot indicators only)
- **Linen and Carbon** palette — organic warmth meets typographic authority
- **High-grain photography** as the primary emotional medium, not illustration
- **Generous whitespace** — content needs room to breathe, especially on the itinerary view
- **Print-on-paper aesthetic** — the interface should feel like a tactile broadsheet, not a typical app

---

## 2. Color System

### 2.1 Semantic Palette (Core Functional Colors)

These are the six colors used for product decisions. Everything else is derived.

| Name | Hex | Use |
|:---|:---|:---|
| **Linen / Base** | `#fdf8f8` | Global background — the "paper" everything is printed on |
| **Carbon / Primary** | `#000000` | All structural elements, body text, borders, solid buttons |
| **Terracotta Alert** | `#C84C32` | Budget warnings, high-crowd indicators, over-budget bars, critical errors |
| **Sage Safe** | `#4A6741` | Low-crowd tags, high-confidence signals, budget within ceiling, "pass" states |
| **Surface White** | `#FFFFFF` | Cards, menus, overlays that must physically lift off the linen base |
| **Carbon Overlay** | `#222222` | Skeptic Sidebar background, dark navigation elements, modal overlays |

### 2.2 Full Token Map (Tailwind Config)

The complete token set used in the Tailwind configuration. Reference these class names in code.

#### Surface Tokens
| Token | Hex | Role |
|:---|:---|:---|
| `surface` | `#fdf8f8` | Base background = Linen |
| `surface-bright` | `#fdf8f8` | Same as surface; used for elevated bright surfaces |
| `surface-dim` | `#ddd9d8` | Dimmed version for dark-mode or muted contexts |
| `surface-white` | `#FFFFFF` | Cards and high-priority components |
| `surface-carbon-overlay` | `#222222` | Skeptic Sidebar, dark overlays |
| `surface-container-lowest` | `#ffffff` | Innermost card surfaces |
| `surface-container-low` | `#f7f3f2` | Chip hover backgrounds |
| `surface-container` | `#f1edec` | Default container fills |
| `surface-container-high` | `#ebe7e6` | Active/selected container states |
| `surface-container-highest` | `#e5e2e1` | Skeleton shimmer endpoint |
| `surface-variant` | `#e5e2e1` | Outline variant fills |
| `surface-tint` | `#5f5e5e` | Tinted surface overlay |

#### Text Tokens
| Token | Hex | Role |
|:---|:---|:---|
| `on-surface` | `#1c1b1b` | Primary body text on linen |
| `on-surface-variant` | `#444748` | Secondary/metadata text, chip labels, nav items |
| `on-background` | `#1c1b1b` | Body text on base background |
| `on-primary` | `#ffffff` | Text on carbon/primary buttons |
| `on-secondary` | `#ffffff` | Text on secondary buttons |
| `on-tertiary` | `#ffffff` | Text on tertiary elements |
| `inverse-surface` | `#313030` | Inverse surface for tooltips |
| `inverse-on-surface` | `#f4f0ef` | Text on inverse surfaces |

#### Primary / Brand Tokens
| Token | Hex | Role |
|:---|:---|:---|
| `primary` | `#000000` | Primary action color = Carbon |
| `primary-container` | `#1c1b1b` | Containers using primary brand |
| `on-primary-container` | `#858383` | Text on primary containers |
| `inverse-primary` | `#c8c6c5` | Inverse primary for dark contexts |
| `primary-fixed` | `#e5e2e1` | Fixed primary tonal |
| `primary-fixed-dim` | `#c8c6c5` | Dim fixed primary |
| `on-primary-fixed` | `#1c1b1b` | Text on fixed primary |
| `on-primary-fixed-variant` | `#474746` | Variant text on fixed primary |

#### Semantic State Tokens
| Token | Hex | Role |
|:---|:---|:---|
| `terracotta-alert` | `#C84C32` | Budget warnings, crowds, errors |
| `sage-safe` | `#4A6741` | Low crowds, confidence, budget-ok |
| `error` | `#ba1a1a` | System/form errors |
| `on-error` | `#ffffff` | Text on error states |
| `error-container` | `#ffdad6` | Error container fills |
| `on-error-container` | `#93000a` | Text inside error containers |

#### Outline Tokens
| Token | Hex | Role |
|:---|:---|:---|
| `outline` | `#747878` | Visible borders, dividers |
| `outline-variant` | `#c4c7c7` | Subtle/inactive borders |

---

## 3. Typography System

### 3.1 Font Pairing

| Face | Family | Voice | When |
|:---|:---|:---|:---|
| **Instrument Serif** | Serif | The Destination — emotional, editorial | Headlines, day labels, hero text |
| **Inter** | Sans-serif | The Engine — precise, data-forward | Body, metadata, costs, labels, chips |

Import in HTML:
```html
<link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Inter:wght@400;500;600&display=swap" rel="stylesheet"/>
```

### 3.2 Type Scale

All scales are defined as Tailwind `fontSize` tokens. Use the token names in class names.

| Token | Family | Size | Weight | Line Height | Letter Spacing | Use |
|:---|:---|:---|:---|:---|:---|:---|
| `display-hero` | Instrument Serif | 80px | 400 | 1.0 | −0.02em | Landing hero headline ("Choose Your Ride") |
| `headline-lg` | Instrument Serif | 48px | 400 | 1.1 | — | Section titles, "The Itinerary" |
| `headline-lg-mobile` | Instrument Serif | 36px | 400 | 1.1 | — | Mobile equivalents of headline-lg |
| `headline-md` | Instrument Serif | 32px | 400 | 1.2 | — | Day card titles, budget totals, card headers |
| `body-lg` | Inter | 18px | 400 | 1.6 | — | Trip description, intro copy |
| `body-md` | Inter | 16px | 400 | 1.6 | — | Activity descriptions, slot content |
| `label-caps` | Inter | 12px | 600 | 1.0 | 0.1em | All metadata labels, button text, section labels ("AGENT ACTIVITY", "LOGISTICS STREAM") |
| `mono-ui` | Inter | 13px | 500 | 1.4 | −0.01em | Agent names, cost figures, chip values, nav links, timeline markers |

### 3.3 Typography Rules

- **Serif = place, emotion, identity** — use it to name where and when, never for data or instructions
- **Inter = engine output** — all numbers, source signals, status text, UI instructions
- `label-caps` is always UPPERCASE and tracked wide; it functions as a journalistic byline
- Never use bold-weight Instrument Serif — the contrast between light serif and Inter weight is the hierarchy
- Line heights for body text (`1.6`) must be preserved; they create the "breathable" broadsheet feel

---

## 4. Spacing System

All spacing tokens map to Tailwind `spacing` extensions. Use these names rather than arbitrary rem values.

| Token | Value | Use |
|:---|:---|:---|
| `stack-sm` | 0.5rem (8px) | Tight intra-component gaps (icon to label, dot to text) |
| `stack-md` | 1rem (16px) | Component-internal padding, slot gaps |
| `stack-lg` | 2rem (32px) | Card padding, inter-card spacing |
| `gutter` | 1.5rem (24px) | Column gaps in multi-column layouts |
| `margin-desktop` | 4rem (64px) | Left/right page margin on desktop |
| `margin-mobile` | 1.25rem (20px) | Left/right page margin on mobile |
| `section-gap` | 5rem (80px) | Major section separations (hero → orchestrator, logistics → itinerary) |

### 4.1 Grid System

- **Desktop:** 12-column fluid grid, 64px outer margins, 24px gutters
- **Mobile:** 4-column fluid grid, 20px outer margins, 16px gutters
- **Breakpoint:** `md` (768px) is the primary desktop/mobile switch; `lg` (1024px) for multi-column itinerary layouts

### 4.2 Layout Patterns

| Pattern | Use | Columns |
|:---|:---|:---|
| **Split Half** | Landing page — editorial photo left, input right | `lg:w-1/2` each |
| **Map + Budget** | Itinerary header — map left, budget breakdown right | `lg:w-1/3` + `lg:w-2/3` |
| **Masonry 2-col** | Day cards — CSS columns, `break-inside-avoid` per card | `md:columns-2` |
| **Agent Activity** | Streaming — agent list left, skeleton center, live data right | ~`w-1/3` + `w-1/3` + `w-1/3` |

---

## 5. Elevation & Depth

No traditional box shadows. Depth is built from tonal layering and intentional borders.

### 5.1 Tonal Layer Stack

```
Layer 0 — Base            #fdf8f8 (Linen) — global page background
Layer 1 — Surface         #FFFFFF (White) — cards, menus — 1px carbon/10% border
Layer 2 — Overlay         #222222 (Carbon) at 90–95% opacity — Skeptic Sidebar, modals
Layer 3 — Interaction     Scale 1.02 + 4px non-diffused shadow on hover
```

### 5.2 Card Hover: "Flat Lift"

The only shadow allowed. Applied on `.group-hover`:
```css
hover:shadow-md hover:-translate-y-1 transition-all duration-300
```
Effect: a physical photograph being lifted off a desk — no diffusion, no glow.

### 5.3 Border Convention

- All card borders: `border border-primary/10` (carbon at 10% opacity)
- Active/focused borders: `border-primary` (full carbon)
- Alert borders: `border-terracotta-alert`
- Dashed (add-new): `border border-dashed border-primary/30`
- Never use box-shadow for visual depth except the Flat Lift hover

---

## 6. Shape Language

**Zero border radius everywhere.** This is non-negotiable.

```css
* { border-radius: 0 !important; }
```

The only exception: `rounded-full` (`border-radius: 9999px`) for notification dot indicators and small circular state marks (active indicator on mobile nav, agent status dots).

**Why:** Sharp edges read as "print" not "app." Rounded corners signal softness and indecision. This product sells precision.

---

## 7. Animation & Motion

### 7.1 Extraction Pulse (`animate-extracting`)

Applied to entity chips during constraint parsing. Signals AI is actively reading the input.

```css
@keyframes pulse-border {
  0%   { border-color: rgba(26,26,26,0.10); box-shadow: 0 0 0 0 rgba(26,26,26,0.00); }
  50%  { border-color: rgba(26,26,26,0.50); box-shadow: 0 0 0 2px rgba(26,26,26,0.05); }
  100% { border-color: rgba(26,26,26,0.10); box-shadow: 0 0 0 0 rgba(26,26,26,0.00); }
}
.animate-extracting {
  animation: pulse-border 2s cubic-bezier(0.4, 0, 0.6, 1) infinite;
}
```

Chips should animate with staggered delay (`animation-delay: 0s, 0.2s, 0.4s, 0.6s`) to mimic sequential extraction.

**Exit state:** After parsing completes (~3.5s), remove `animate-extracting`, add `border-primary/40`, and change the "Parsing..." indicator to `✓ Locked` in `sage-safe`.

### 7.2 Skeleton Shimmer

Used during multi-agent streaming. Linen-to-White gradient sweep over sharp-edged blocks.

```css
@keyframes shimmer {
  0%   { background-position: -200% 0; }
  100% { background-position: 200% 0; }
}
.skeleton {
  background: linear-gradient(90deg, #f1edec 25%, #ffffff 50%, #f1edec 75%);
  background-size: 200% 100%;
  animation: shimmer 1.5s ease-in-out infinite;
}
```

### 7.3 Streaming Card Border

While a day card is being actively populated by an agent, its border pulses in Carbon:

```css
@keyframes agent-pulse {
  0%, 100% { border-color: rgba(0,0,0,0.10); }
  50%       { border-color: rgba(0,0,0,0.40); }
}
.agent-writing { animation: agent-pulse 1.8s ease-in-out infinite; }
```

### 7.4 Image Reveal (Grayscale → Color)

Day card images load in grayscale and transition to color on hover — the "world coming to life":

```css
img { filter: grayscale(50%); transition: filter 700ms ease; }
.group:hover img { filter: grayscale(0%); }
```

### 7.5 Sidebar Slide

```css
/* Open */  translateX(0)    transition: transform 300ms ease-in-out
/* Closed */ translateX(100%) transition: transform 300ms ease-in-out
```

Backdrop overlay: `bg-surface-carbon-overlay/20 backdrop-blur-sm`, fades in/out with `opacity-0 → opacity-100` over 300ms.

### 7.6 Global Timing Guidelines

| Interaction | Duration | Easing |
|:---|:---|:---|
| Color transitions (hover) | 200ms | `ease` |
| Card lift | 300ms | `ease` |
| Image reveal (grayscale) | 700ms | `ease` |
| Sidebar slide | 300ms | `ease-in-out` |
| Skeleton shimmer | 1500ms | `ease-in-out` |
| Extraction pulse | 2000ms | `cubic-bezier(0.4,0,0.6,1)` |
| Agent border pulse | 1800ms | `ease-in-out` |

---

## 8. Component Library

### 8.1 Navigation — TopNavBar

**Desktop only.** Sticky, linen background, 1px carbon/10% bottom border. Flat — no shadow.

```
[ Logo (Instrument Serif, headline-md) ]  [ Explore · Itineraries · Journal (label-caps) ]  [ 🔔  👤  PLAN TRIP ]
```

- **Active nav link:** `border-b-2 border-primary pb-1` — underline only, no background
- **Inactive nav link:** `text-on-surface-variant`, color transitions to `text-primary` on hover
- **PLAN TRIP button:** Solid carbon, linen text, label-caps, uppercase — same shape as all buttons (0px radius)
- Z-index: `z-50`; position: `sticky top-0`

**State variants:**
- **Landing/Parsing:** "Explore" is active
- **Streaming:** Minimal nav — logo only + account icon (reduce cognitive load during generation)
- **Itinerary:** "Itineraries" is active

---

### 8.2 Navigation — BottomNavBar (Mobile Only)

Fixed to bottom. Linen background, 1px carbon/10% top border. Three items only.

| Item | Icon | State |
|:---|:---|:---|
| Planner | `edit_note` | Active on landing/parse |
| Active Plan | `auto_awesome` | Active on streaming + itinerary; has active dot indicator |
| Account | `person` | — |

Active state: `text-primary font-bold`. Active indicator: `w-2 h-2 bg-primary rounded-full` absolute positioned top-right of the icon.

Z-index: `z-40`; position: `fixed bottom-0`.

---

### 8.3 Hero Text Input

The primary user-facing AI interface. Full-width, **border-bottom only** — no box.

```
[ DEFINE THE PARAMETERS  ←label-caps ]
[ Plan a 5-day trip to Japan...       ←headline-md/lg size, Instrument Serif, text-primary ]
                                                                     [ ✏ edit icon ]
```

- `border-0 border-b-2 border-primary/20` — baseline only at 20% opacity
- `focus:border-primary` — full carbon on focus
- `focus:ring-0` — no browser focus ring; the border is sufficient
- `resize-none`, auto-expand via JS `scrollHeight`
- Font: `font-headline-md text-headline-md` (mobile) / `font-headline-lg text-headline-lg` (desktop)
- Placeholder: `text-on-surface-variant/40`
- The edit pencil icon at bottom-right brightens to full carbon on `group-focus-within`

---

### 8.4 Entity Chips

Compact structured containers representing extracted constraints. Appear below the input after parsing.

**Anatomy:**
```
[ 📍 Destination:  Japan  ]  ← border box, icon + label + value
```

- Container: `inline-flex items-center gap-2 border border-primary/15 bg-surface-white px-4 py-2`
- Icon: `material-symbols-outlined text-on-surface-variant text-sm` (outlined style)
- Label: `font-medium text-on-surface-variant` (Semi-bold Inter)
- Value: `text-primary` (full carbon, no extra weight)
- Border radius: 0px always

**States:**

| State | Visual |
|:---|:---|
| **Extracting** | `animate-extracting` — pulsing border; each chip staggered by 0.2s |
| **Locked** | `border-primary/40` — static heavier border; parsing indicator turns `✓ Locked` in sage-safe |
| **Hover** | `bg-surface-container-low` background fill; icon and label shift to `text-primary` |
| **Editable** | On click: chip becomes an inline editable field; re-triggers parsing |

**Chip types by icon:**
| Chip | Icon |
|:---|:---|
| Destination | `location_on` |
| Duration | `schedule` |
| Budget | `payments` |
| Focus/Preferences | `tune` |
| Anti-preferences | `do_not_disturb_on` or `block` |

**Add Parameter:**
Dashed border, no fill, `border border-dashed border-primary/30`. On hover: solid `border-primary`. Icon: `add`.

---

### 8.5 Orchestrator Status Indicator

Displayed in the parsing section header.

- Section label: `THE ORCHESTRATOR` — `font-mono-ui text-mono-ui text-on-surface-variant uppercase tracking-wide`
- Status pill (right-aligned):
  - **Parsing:** `animate-pulse` + `■ Parsing...` — small square indicator `w-2 h-2 bg-primary rounded-none`
  - **Locked:** `■ Locked` in `text-sage-safe` (no pulse, Material `check_circle` icon)
  - **Error:** `■ Error` in `text-terracotta-alert`

Separator: `border-t border-primary/10` above the orchestrator section.

---

### 8.6 Confirm & Plan Button (Primary CTA)

```
[ CONFIRM & PLAN  → ]
```

- `bg-primary text-surface-white px-10 py-5 font-label-caps text-label-caps uppercase tracking-widest`
- Icon: `arrow_forward` (filled) inline right
- Hover: `bg-surface-carbon-overlay` (slightly lighter than pure black)
- Active: `scale-95 duration-200`
- Mobile: `w-full`; Desktop: `w-auto`

---

### 8.7 Multi-Agent Streaming View

The generation screen. Minimal chrome — nav reduced to logo + account only.

**Header:**
```
CRAFTING ITINERARY            ← label-caps
Our agents are currently      ← body-lg, text-on-surface-variant
analyzing, verifying, and
assembling your perfect journey.
```

**Three-panel layout:**

#### Left Panel — Agent Activity Feed

```
AGENT ACTIVITY                              ← label-caps, uppercase
─────────────────────────────────────────
■  Destination Research (75%)               ← agent status row
   Finding hidden gems...                   ← status text, text-on-surface-variant

■  Logistics Agent (40%)
   Optimizing rail routes...

■  Budget Agent (20%)
   Validating seasonal rates...

──────────────────────────────────────────
[⚙] Review Agent Verification              ← pending, with loading bar underneath
    ████████░░░░░░░░░░░░░░
```

Each agent row:
- Status dot: `w-2.5 h-2.5 bg-primary rounded-none` (solid = active), `bg-on-surface-variant/30 rounded-none` (pending)
- Agent name + percentage: `font-mono-ui text-mono-ui text-primary`
- Status subtext: `font-mono-ui text-mono-ui text-on-surface-variant`
- Review Agent: separate bordered card, dashed border while pending, uses `text-terracotta-alert` for the verification icon (it is the trust gate)
- Review pending: thin progress bar beneath with skeleton shimmer

#### Center Panel — Skeleton Itinerary

Day cards emerge progressively. Each card starts as a skeleton block and fills in:
- Card border pulses (`agent-writing` animation) while being written
- Title area: text fades from skeleton to actual serif headline
- Skeleton blocks: `bg-surface-container` with shimmer
- Day number (`Day 1 · Tokyo Arrival`) appears first; activity content fills after

#### Right Panel — Live Data Streams

Two sub-panels appear and fill as the relevant agents complete:

**Logistics Stream panel:**
```
LOGISTICS STREAM                    ● (live dot, text-sage-safe)
─────────────────────────────────────
NRT to Shinjuku         55m via Narita Express
Shinjuku to Shibuya     7m via Yamanote
```

**Live Budget Ticker panel:**
```
LIVE BUDGET TICKER
─────────────────────────────────────
Stay          $240/nt
              ████████████░░░░

Transport     $45
              ████░░░░░░░░░░░
```
- Bars are `h-0.5 bg-primary` growing horizontally as values arrive
- Live dot: `w-2 h-2 bg-sage-safe rounded-full animate-pulse`

---

### 8.8 Budget Breakdown Card

In the verified itinerary view. White card, 1px border, "Flat Lift" on hover.

**Header row:**
```
Logistics                              AI Rationale 🧠
← headline-md                         ← mono-ui, opens Skeptic Sidebar
```

**Category bars:**
```
Stay         ████████████░░░░░░░░     $1,200
Transport    ██████░░░░░░░░░░░░░░     $650
Food         █████░░░░░░░░░░░░░░░     $500
Activities   ██░░░░░░░░░░░░░░░░░░     $300
```

Each bar row:
- Label: `w-24 text-on-surface-variant font-mono-ui text-mono-ui`
- Track: `flex-grow h-2 bg-surface-container relative overflow-hidden`
- Fill: `absolute inset-y-0 left-0 bg-primary` — width percentage reflects budget share
- **Alert state:** Fill bar turns `bg-terracotta-alert` when category exceeds a healthy threshold (e.g., "Stay" > 50% of total)
- Value: `w-16 text-right font-mono-ui text-mono-ui`

**Estimated Total (top right of header section):**
```
Estimated Total       ← mono-ui, text-on-surface-variant
$2,650                ← headline-md, text-primary
```

---

### 8.9 Budget Alert Component

Appears below the budget card when an overage is detected.

```
┌─── border-terracotta-alert ─────────────────────────────────────────┐
│ ⚠  BUDGET ALERT                          [ SUGGESTED CHEAPER SWAP ] │
│    Central Tokyo hotel rates are                                     │
│    historically high for these dates.                                │
└──────────────────────────────────────────────────────────────────────┘
```

- Container: `border border-terracotta-alert bg-surface-bright p-stack-md`
- Icon: `warning` filled, `text-terracotta-alert`
- Label: `font-mono-ui text-mono-ui font-bold uppercase tracking-wider text-terracotta-alert`
- Body: `font-body-md text-body-md text-on-surface`
- Button: `border border-terracotta-alert text-terracotta-alert font-label-caps uppercase px-4 py-2` with `hover:bg-terracotta-alert hover:text-surface-white`
- Clicking triggers a targeted re-run of the Budget + Logistics agents

---

### 8.10 Day Card (Masonry Item)

The primary content unit. Variable height by design — masonry columns control placement.

**Anatomy:**
```
┌─────────────────────────────────────────┐
│  [EDITORIAL PHOTOGRAPH — 4:3 or 3:4]   │
│                          [Low Crowds ✓] │  ← crowd tag overlay
│                                         │
│  Day 1 · Arrival          ← mono-ui    │
│  Tokyo Immersion           ← headline-md│  ← gradient from bottom
└─────────────────────────────────────────┘
  ● Morning                          [🧠] │
  │  Settle into Shinjuku hotel.          │
  │                                       │
  ● Afternoon                       [🧠] │
  │  Explore Meiji Jingu.                 │
  │                                       │
  ● Evening                               │
     Omakase dinner in Shibuya.           │
```

**Container:** `bg-surface-white border border-primary/10 overflow-hidden flex flex-col`  
**Hover:** `hover:shadow-md hover:-translate-y-1 transition-all duration-300`

**Photograph area:**
- `aspect-[4/3]` (Day 1 style) or `aspect-[3/4]` (Day 2 style) — vary for masonry rhythm
- Image: `grayscale-[50%] group-hover:grayscale-0 transition-all duration-700`
- Gradient overlay at bottom: `bg-gradient-to-t from-surface-carbon-overlay/80 to-transparent`
- Day label on gradient: `font-mono-ui text-mono-ui text-surface-white/80 uppercase tracking-widest`
- Day title on gradient: `font-headline-md text-headline-md text-surface-white`

**Crowd/Confidence Tag (on image):**  
Positioned `absolute top-stack-md right-stack-md`. See section 8.11.

**Timeline Slots:**
Each slot uses a vertical connector pattern. See section 8.12.

---

### 8.11 Crowd & Confidence Tags

Positioned as absolute overlays on day card photographs. Two variants:

**Low Crowds / Safe:**
```
[ ✓ Low Crowds ]  ← bg-sage-safe text-surface-white
```
`bg-sage-safe text-surface-white px-2 py-1 border border-surface-white/20 backdrop-blur-sm`
Icon: `groups` outlined, `text-[14px]`
Label: `font-mono-ui text-mono-ui text-[10px] uppercase`

**Peak Hours / Crowded (warning):**
```
[ ! Peak Hours ]  ← bg-terracotta-alert text-surface-white
```
Same structure but `bg-terracotta-alert`.

**Confidence Signal (Skeptic Sidebar inline):**
When source confidence is shown inside the sidebar:
```
Source: Google Places API                ← sage-safe for verified
Source: Estimated (seasonal avg.)        ← on-surface-variant for estimated
Source: Unverified                       ← terracotta-alert for unverified/demoted
```

---

### 8.12 Timeline Slot System (within Day Cards)

The morning/afternoon/evening breakdown within each day card.

**Structure (each slot):**
```
● ─── [slot connector: absolute left-0, border-primary/20 vertical line]
      Morning                    [🧠]    ← mono-ui label + rationale icon
      Settle into hotel...              ← body-md content
```

- Outer row: `flex items-start gap-stack-sm relative pl-6`
- Connector dot: `absolute left-0 top-1 w-2 h-2 rounded-none border border-primary bg-surface-white` (empty = minor) or `bg-primary` (filled = primary activity)
- Vertical line (except last slot): `absolute left-1 top-3 bottom-[-16px] w-[1px] bg-primary/20`
- Slot label: `font-mono-ui text-mono-ui text-on-surface-variant` 
- Rationale icon `🧠`: `psychology` symbol from Material, `text-outline hover:text-primary`, triggers Skeptic Sidebar

**Filled dot** = main activity of the day. **Empty dot** = secondary/supporting activity.

**Cost annotation:** When an activity has a price, append `~$85 est.` in `text-on-surface-variant font-mono-ui` at the right edge of the slot.

---

### 8.13 Skeptic Sidebar

A right-side drawer providing transparency into AI reasoning. The "trust layer" of the product.

**Trigger:** The `🧠 psychology` icon on individual activity slots, or "AI Rationale" button in the Budget card.

**Container:** `fixed inset-y-0 right-0 w-80 z-50`  
Background: `bg-surface-carbon-overlay opacity-95`  
Entry/exit: `translate-x-full → translate-x-0`, 300ms ease-in-out

**Header:**
```
SKEPTIC SIDEBAR                          [✕]
AI Logic & Sources
```
- Title: `font-label-caps text-label-caps text-surface-white uppercase`
- Subtitle: `font-mono-ui text-mono-ui text-on-tertiary-container`
- Border: `border-b border-surface-white/20`

**Navigation items (internal):**
```
🧭 Destinations
✈  Logistics
💳 Budget
🧠 Rationale   ← active item: bg-on-surface-variant/20, text-surface-white font-bold
```
Each: `flex items-center gap-3 p-3 font-mono-ui text-mono-ui text-on-tertiary-container hover:bg-on-surface-variant/10`

**Rationale content panel (when item is active):**
```
WHY THIS?
Recommended because it's 40% less
crowded than Senso-ji on Tuesdays.

SOURCE
Google Places Live API
Confidence: High ✓            ← sage-safe

EST. COST RANGE
$12–18 per person (entry fee)
Based on seasonal pricing data
```

**Footer actions:**
```
[ EXPORT PDF ]
⚙ Settings
```
Export PDF: `w-full bg-surface-white text-primary font-label-caps uppercase py-3`
Separator: `border-t border-surface-white/20`

**Backdrop overlay:** `fixed inset-0 bg-surface-carbon-overlay/20 backdrop-blur-sm` — closes sidebar on click.

---

### 8.14 Floating Nudge Input

A persistent refinement entry point docked to the bottom-right of the verified itinerary view. Enables targeted re-runs without disrupting the full view.

```
┌──────────────────────────────────────────┐
│ ✏  Make day 3 cheaper...         [send→] │
└──────────────────────────────────────────┘
```

- Container: `fixed bottom-24 md:bottom-12 right-margin-mobile md:right-margin-desktop w-full max-w-sm z-30`
- Box: `bg-surface-white border border-surface-carbon-overlay shadow-xl flex items-center p-2`
- Focus ring: `focus-within:ring-1 focus-within:ring-primary`
- Input: `bg-transparent border-none focus:ring-0 font-body-md text-body-md placeholder:text-on-surface-variant/50 text-primary px-3`
- Send button: `bg-primary text-on-primary p-2` with `send` icon, `hover:bg-surface-carbon-overlay`

**Interaction model:** On submission, only the affected agents are re-run. Spinner appears within the specific day card being updated, not the whole page.

---

### 8.15 Map Component

Positioned `lg:w-1/3` in the itinerary header. Grayscale treatment by default, full color on hover.

- Image: `w-full h-full object-cover grayscale opacity-60 mix-blend-multiply`
- Hover: `group-hover:grayscale-0 group-hover:opacity-100 transition-all duration-700`
- Overlay border: `absolute inset-0 border border-primary/10 pointer-events-none`
- Label chip: `absolute bottom-stack-md left-stack-md bg-surface-white border border-primary/10 px-3 py-1 font-mono-ui text-mono-ui text-primary`

---

### 8.16 Review Verdict Banner

Shown after itinerary delivery. Collapsed by default; expandable.

**Pass state:**
```
┌─── border-sage-safe ─────────────────────────────────────────────┐
│ ✓  PLAN VERIFIED                                                  │
│    All 6 constraints passed. Duration ✓  Cities ✓  Budget ✓      │
│    Preferences ✓  Crowds ✓  Travel Time ✓                        │
└──────────────────────────────────────────────────────────────────┘
```

**Fail / repair state:**
```
┌─── border-terracotta-alert ──────────────────────────────────────┐
│ ⟳  REFINING PLAN  (Attempt 1 of 2)                              │
│    Budget $3,180 exceeds ceiling. Re-running Budget + Logistics. │
└──────────────────────────────────────────────────────────────────┘
```

**Honest gap state (after 2 repair attempts):**
```
┌─── border-primary/30 ────────────────────────────────────────────┐
│ ⚠  CLOSEST FEASIBLE PLAN                                         │
│    We couldn't fit all constraints. Budget is $3,050 (over by    │
│    $50). Here's the closest plan — see suggested swaps above.    │
└──────────────────────────────────────────────────────────────────┘
```

---

### 8.17 Impossible Brief / Counter-Proposal State

Triggered when the Orchestrator detects infeasibility at parse time.

```
┌─── border-primary/20 ─────────────────────────────────────────────┐
│  We couldn't meet all constraints.                                  │
│  Here is the closest feasible plan:                                 │
│                                                                     │
│  Option A: 3 days (within $300)      [ SEE PLAN ]                 │
│  Option B: 5 days with $1,200 budget [ SEE PLAN ]                 │
└─────────────────────────────────────────────────────────────────────┘
```

- Container uses `bg-surface-white border border-primary/20`
- Each option button: `border border-primary text-primary font-label-caps uppercase px-4 py-2`
- Style: same editorial voice, not an error — the system is being transparent, not apologetic

---

### 8.18 Graceful Degradation States

When a tool or data source fails, UI never shows empty strings, "NaN", or blank cards.

| Failure | UI Signal |
|:---|:---|
| Hotel pricing unavailable | `~$250 (estimated — seasonal average)` with greyed clock icon |
| Maps/routing unavailable | `~2.5h Tokyo→Kyoto (estimated)` label, italic |
| Activity pricing unavailable | `Price on-site recommended` |
| Agent timeout | Partial card with `⚠ This section is being completed...` label in mono-ui |

All estimates displayed with `~` prefix and `(est.)` suffix. Never omit; never fabricate false precision.

---

### 8.19 Buttons

Two variants. All sharp edges (0px radius), label-caps, uppercase.

**Primary — Solid Carbon:**
```css
bg-primary text-surface-white font-label-caps uppercase
hover:bg-surface-carbon-overlay
active:scale-95 transition-transform duration-200
```
Usage: Confirm & Plan, Plan Trip, Export PDF

**Secondary — Outlined:**
```css
border border-primary text-primary font-label-caps uppercase
hover:bg-surface-container-low
active:scale-95 transition-transform duration-200
```
Usage: "Suggested Cheaper Swap" (in terracotta variant: `border-terracotta-alert text-terracotta-alert hover:bg-terracotta-alert hover:text-surface-white`)

**Icon button (bare):**
```css
text-on-surface-variant hover:text-primary transition-colors duration-200
```
Usage: Notification bell, account icon, sidebar rationale trigger

---

## 9. Screen-by-Screen UX Flows

### 9.1 Screen 1: Landing + Constraint Parsing

**Goal:** Convert a free-text brief into validated, editable structured constraints with zero friction. No signup wall.

**Layout:** Full-screen split (`lg:flex-row`)
- **Left half:** Full-bleed editorial photograph of the destination, no UI — purely emotional
  - Mobile: collapsed to a `min-h-[50vh]` header band with a linen gradient fade; serif headline overlaid
  - Desktop: `lg:min-h-screen`, no text overlay
- **Right half:** Linen background, vertically centered content column (`max-w-2xl mx-auto`)

**Content flow (right panel):**
```
"Choose Your Ride"               ← display-hero, hidden on mobile
DEFINE THE PARAMETERS            ← label-caps, uppercase, tracked
[  Plan a 5-day trip...  ✏ ]    ← Hero input
─────────────────────────────
THE ORCHESTRATOR          Parsing...
[ Destination: Japan ] [ Duration: 5 Days ] [ Budget: $3,000 ] [ Focus: Food, Temples ] [ + Add ]
─────────────────────────────
Aesthetic: Informed Wanderlust...       [ CONFIRM & PLAN → ]
```

**Parsing interaction sequence:**
1. User types brief and submits
2. Input freezes; headline fades to background; Orchestrator section appears with `Parsing...` pulse
3. Chips appear one by one (staggered), each with `animate-extracting` border pulse
4. After ~3.5s: all chips solidify to `border-primary/40`; indicator changes to `✓ Locked` in sage-safe
5. CTA button enables (was disabled or greyed during parsing)

**Missing constraint handling:**
- If budget is null: Budget chip appears as `[ Budget: Not set ]` with dashed border; clicking opens inline budget input
- If cities are null: Orchestrator may ask inline "Which cities?" with a small text prompt beneath the chips

---

### 9.2 Screen 2: Multi-Agent Streaming

**Goal:** Communicate that intelligent, parallel work is happening while delivering progressive value — never a blank spinner.

**Layout:** Three-panel (`flex-row`)
- Left (~30%): Agent Activity feed
- Center (~40%): Skeleton itinerary growing in real-time
- Right (~30%): Live data streams (Logistics + Budget tickers)

**Streaming UX principles:**
- **No spinners** — the absence of a spinner is a product decision, not a neglect
- The first day skeleton card appears within 3s of generation starting
- Day card borders pulse (`agent-writing`) while the Destination Research agent is writing to them
- Budget bars in the right panel grow incrementally as Budget agent emits values
- Logistics routes appear as soon as the Logistics agent locks city-pair data
- Review Agent row remains greyed/dashed until all three workers complete; then activates with its own pulsing icon
- Once Review passes: all borders stop pulsing simultaneously; a brief `✓` flashes across the top before transitioning to Screen 3

**Agent status progression:**
```
[Active]   ■ Destination Research (75%)  "Finding hidden gems..."
[Active]   ■ Logistics Agent (40%)       "Optimizing rail routes..."
[Active]   ■ Budget Agent (20%)          "Validating seasonal rates..."
[Pending]  □ Review Agent Verification   [████░░░░░░░]
```

→ After all three complete:
```
[Done]     ✓ Destination Research        Complete
[Done]     ✓ Logistics Agent             Complete
[Done]     ✓ Budget Agent                Complete
[Running]  ⟳ Review Agent Verification  "Running constraint checks..."
```

→ After Review passes:
```
[Done]     ✓ Review Agent Verification   ALL CHECKS PASSED
```

---

### 9.3 Screen 3: Verified Itinerary

**Goal:** Deliver a trustworthy, editable, actionable itinerary. The trust payoff.

**Layout:** Single-column on mobile; two-zone on desktop with sticky map + budget header

**Header section:**
```
Japan Trip                                        Estimated Total
An immersive 5-day journey...                     $2,650
─────────────────────────────────────────────────────────────────
[MAP  1/3 width]    [BUDGET BREAKDOWN CARD  2/3 width]
                    Stay    ████████████ $720
                    Transport ██████    $260
                    Food    ██████████  $600
                    Activities ████     $450
                    ─────────────────────────
                    [ BUDGET ALERT — Terracotta ]
                    [ SUGGESTED CHEAPER SWAP ]
```

**The Itinerary section:**
```
The Itinerary                                     ← headline-lg
──────────────────────────────────────────────────
[Day 1 Card — 4:3 image]     [Day 2 Card — 3:4 image]
[Day 3 Card — 4:3 image]     [Day 4 Card — 1:1 image]
                [Day 5 Card — 4:3 image]
```
Cards arranged in 2-column masonry on desktop, single column on mobile.

**Floating Nudge Input:** Bottom-right, always visible, `position:fixed`.

**Skeptic Sidebar:** Opens on any `🧠` icon click. Slides from right.

**Page footer area:**
After the last day card, a collapsed "Review Results" section shows the constraint checklist, then "Refinement prompts" — suggested nudge phrases the user can tap.

---

## 10. Frontend Architecture

### 10.1 Tech Stack Mapping

| Layer | Choice | Rationale |
|:---|:---|:---|
| **CSS Framework** | Tailwind CSS (with `forms`, `container-queries` plugins) | Token system maps directly to class names |
| **Fonts** | Google Fonts CDN (Instrument Serif + Inter) | Preconnect for performance |
| **Icons** | Material Symbols Outlined (variable font) | Consistent with editorial tone; variable weight |
| **Streaming** | Server-Sent Events (SSE) or WebSockets | Progressive itinerary delivery |
| **Working state** | Redis keyed by `request_id` | Low-latency cross-agent shared state |
| **Durable store** | Postgres | Versioned itineraries for save/share/refine |

### 10.2 Tailwind Configuration Reference

```js
tailwind.config = {
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        "surface": "#fdf8f8",
        "surface-bright": "#fdf8f8",
        "surface-dim": "#ddd9d8",
        "surface-white": "#FFFFFF",
        "surface-carbon-overlay": "#222222",
        "surface-container-lowest": "#ffffff",
        "surface-container-low": "#f7f3f2",
        "surface-container": "#f1edec",
        "surface-container-high": "#ebe7e6",
        "surface-container-highest": "#e5e2e1",
        "surface-tint": "#5f5e5e",
        "surface-variant": "#e5e2e1",
        "on-surface": "#1c1b1b",
        "on-surface-variant": "#444748",
        "on-background": "#1c1b1b",
        "on-primary": "#ffffff",
        "on-secondary": "#ffffff",
        "on-tertiary": "#ffffff",
        "inverse-surface": "#313030",
        "inverse-on-surface": "#f4f0ef",
        "primary": "#000000",
        "primary-container": "#1c1b1b",
        "on-primary-container": "#858383",
        "inverse-primary": "#c8c6c5",
        "primary-fixed": "#e5e2e1",
        "primary-fixed-dim": "#c8c6c5",
        "on-primary-fixed": "#1c1b1b",
        "on-primary-fixed-variant": "#474746",
        "secondary": "#5e5e5b",
        "secondary-container": "#e1dfdb",
        "on-secondary-container": "#63635f",
        "secondary-fixed": "#e4e2dd",
        "secondary-fixed-dim": "#c8c6c2",
        "on-secondary-fixed": "#1b1c19",
        "on-secondary-fixed-variant": "#474744",
        "tertiary": "#000000",
        "tertiary-container": "#1c1b1a",
        "on-tertiary-container": "#868382",
        "tertiary-fixed": "#e6e2df",
        "tertiary-fixed-dim": "#cac6c4",
        "on-tertiary-fixed": "#1c1b1a",
        "on-tertiary-fixed-variant": "#484645",
        "outline": "#747878",
        "outline-variant": "#c4c7c7",
        "terracotta-alert": "#C84C32",
        "sage-safe": "#4A6741",
        "error": "#ba1a1a",
        "on-error": "#ffffff",
        "error-container": "#ffdad6",
        "on-error-container": "#93000a",
        "background": "#fdf8f8"
      },
      borderRadius: {
        DEFAULT: "0px",
        lg: "0px",
        xl: "0px",
        full: "9999px"
      },
      spacing: {
        "stack-sm": "0.5rem",
        "stack-md": "1rem",
        "stack-lg": "2rem",
        "gutter": "1.5rem",
        "margin-desktop": "4rem",
        "margin-mobile": "1.25rem",
        "section-gap": "5rem"
      },
      fontFamily: {
        "display-hero": ["Instrument Serif", "serif"],
        "headline-lg": ["Instrument Serif", "serif"],
        "headline-lg-mobile": ["Instrument Serif", "serif"],
        "headline-md": ["Instrument Serif", "serif"],
        "body-lg": ["Inter", "sans-serif"],
        "body-md": ["Inter", "sans-serif"],
        "label-caps": ["Inter", "sans-serif"],
        "mono-ui": ["Inter", "sans-serif"]
      },
      fontSize: {
        "display-hero":       ["80px", { lineHeight:"1.0", letterSpacing:"-0.02em", fontWeight:"400" }],
        "headline-lg":        ["48px", { lineHeight:"1.1", fontWeight:"400" }],
        "headline-lg-mobile": ["36px", { lineHeight:"1.1", fontWeight:"400" }],
        "headline-md":        ["32px", { lineHeight:"1.2", fontWeight:"400" }],
        "body-lg":            ["18px", { lineHeight:"1.6", fontWeight:"400" }],
        "body-md":            ["16px", { lineHeight:"1.6", fontWeight:"400" }],
        "label-caps":         ["12px", { lineHeight:"1.0", letterSpacing:"0.1em", fontWeight:"600" }],
        "mono-ui":            ["13px", { lineHeight:"1.4", letterSpacing:"-0.01em", fontWeight:"500" }]
      }
    }
  }
}
```

### 10.3 CSS Global Override

```css
* { border-radius: 0 !important; }

@keyframes pulse-border {
  0%   { border-color: rgba(26,26,26,0.10); box-shadow: 0 0 0 0 rgba(26,26,26,0.00); }
  50%  { border-color: rgba(26,26,26,0.50); box-shadow: 0 0 0 2px rgba(26,26,26,0.05); }
  100% { border-color: rgba(26,26,26,0.10); box-shadow: 0 0 0 0 rgba(26,26,26,0.00); }
}
.animate-extracting { animation: pulse-border 2s cubic-bezier(0.4,0,0.6,1) infinite; }

::-webkit-scrollbar { width: 8px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: #e5e2e1; }
```

### 10.4 Frontend State Object (SSE Payload)

The frontend subscribes to `agent_update` events and performs localized DOM updates.

```json
{
  "trip_id": "uuid",
  "status": "researching_logistics",
  "agents": {
    "orchestrator": { "status": "complete", "progress": 100 },
    "destination":  { "status": "streaming", "progress": 75, "message": "Finding hidden gems..." },
    "logistics":    { "status": "active",    "progress": 40, "message": "Optimizing rail routes..." },
    "budget":       { "status": "active",    "progress": 20, "message": "Validating seasonal rates..." },
    "review":       { "status": "pending",   "progress": 0 }
  },
  "partial_itinerary": {
    "days_complete": 2,
    "days_streaming": [1],
    "days_pending": [3, 4, 5]
  },
  "live_budget": {
    "stay": { "per_night": 240, "bars_pct": 45 },
    "transport": { "total": 45, "bars_pct": 10 }
  },
  "live_logistics": [
    { "from": "NRT", "to": "Shinjuku", "duration": "55m", "mode": "Narita Express" }
  ],
  "constraints_met": null
}
```

Frontend update logic:
- On `destination.status === "streaming"`: Add `agent-writing` class to affected day card borders
- On `budget` value arrival: Animate budget bar `width` percentage; update ticker values
- On `review.status === "complete" && review.pass === true`: Remove all `agent-writing` classes; flash "✓ ALL CHECKS PASSED"; route to Screen 3
- On `review.pass === false && repair_attempt < 2`: Show repair banner, re-animate affected cards
- On `repair_attempt >= 2 && review.pass === false`: Show "Closest Feasible Plan" banner

---

## 11. Responsive Behavior

### 11.1 Screen 1 — Landing + Parsing

| Breakpoint | Behavior |
|:---|:---|
| Mobile (`< md`) | Editorial photo becomes top hero band (`min-h-[50vh]`); serif headline overlaid with linen gradient; input + chips full-width below |
| Desktop (`≥ lg`) | Full split-screen; photo occupies left half at full viewport height; no text on image |

### 11.2 Screen 2 — Streaming

| Breakpoint | Behavior |
|:---|:---|
| Mobile | Single-column stacked: Agent Activity → Skeleton cards → Live tickers below |
| Desktop | Three-panel horizontal layout |

### 11.3 Screen 3 — Itinerary

| Breakpoint | Behavior |
|:---|:---|
| Mobile | Map + budget stack vertically; day cards single-column; floating nudge input `bottom-24` to clear mobile nav |
| Desktop | Map `1/3` + budget `2/3` side-by-side; masonry `2-column` day cards; floating nudge input `bottom-12` |

### 11.4 Navigation

| Breakpoint | Nav shown |
|:---|:---|
| Mobile | TopNavBar hidden; BottomNavBar fixed |
| Desktop | TopNavBar sticky; BottomNavBar hidden |

---

## 12. Imagery Guidelines

### 12.1 Photography Style

- **High-grain, cinematic texture** — not polished stock-photo smoothness
- **Editorial color grading** — warm, slightly desaturated; not Instagram saturated
- **Subject framing** — landscapes, streets, food, temples at human scale; avoid generic postcard angles
- **Default treatment in UI:** `grayscale-[50%]` — world is "in waiting"; hover reveals full color

### 12.2 Hero Photo (Landing)

- Full-bleed, auto-playing video (muted, looped) where available; static photograph fallback
- Minimal post-processing — the grain and natural light are the aesthetic
- On mobile: top 50vh only; gradient fade to linen at the bottom edge

### 12.3 Day Card Photos

- Alternate aspect ratios (`4:3`, `3:4`, `1:1`) per card to create masonry height variation
- Never crop a face; travel photography should be landscape/environment-first
- Gradient overlay (`from-surface-carbon-overlay/80`) must not obscure more than bottom 40% of image

### 12.4 Map Imagery

- Grayscale + `mix-blend-multiply` to integrate with linen background
- Hover removes grayscale — the map "activates" when the user interacts
- Minimal/blueprint aesthetic preferred over colorful map tiles

---

## 13. Accessibility

- **Contrast:** Carbon (`#000000`) on Linen (`#fdf8f8`) far exceeds AA/AAA thresholds. Terracotta on white passes AA.
- **Focus states:** `focus:border-primary` on inputs; `focus-within:ring-1 focus-within:ring-primary` on composite containers. No outlines removed without replacement.
- **Semantic HTML:** Day cards use `<article>`; nav uses `<nav>`; sidebar uses `<aside>`; sections use `<section>`. 
- **Icon accessibility:** All `material-symbols-outlined` icons that carry meaning need `aria-label` or adjacent visible text. Decorative icons get `aria-hidden="true"`.
- **Animation:** All animations should respect `prefers-reduced-motion`. The extraction pulse and skeleton shimmer should freeze; card grayscale transitions and sidebar slide can remain.
- **Keyboard navigation:** Sidebar closes on `Escape`; focus trapped inside sidebar when open; focus returns to trigger on close.
- **Screen readers:** Streaming status changes should use `aria-live="polite"` for agent progress announcements.

---

## 14. Design Decisions Log

Critical choices and why they were made — so future contributors don't inadvertently reverse them.

| Decision | Rationale |
|:---|:---|
| **0px border radius everywhere** | Differentiates from competitor "bubble app" aesthetic; reinforces print/paper mental model |
| **Linen base (not pure white)** | Reduces eye strain; gives photography a warm, analog "printed" context |
| **No spinners during generation** | A spinner communicates waiting; a growing skeleton communicates progress — the distinction is product-level trust |
| **Serif for place names only** | Prevents serif from becoming background noise; its appearance signals "this is about a destination" |
| **Grayscale-to-color image transition** | World is "latent" until the user engages; reveals full emotional color on interaction — not a gimmick, a metaphor |
| **Terracotta for crowd warnings** | Same color for budget alerts AND crowd alerts — constraint violations share a semantic color; users learn it fast |
| **Skeptic Sidebar in carbon dark** | Maximum contrast with the linen page signals a mode shift: you're now looking at "behind the scenes" — it should feel different |
| **Review Agent uses frontier-class model** | A false "pass" is the worst failure; the UI (and the cost allocation) reflects this priority |
| **Repair loop capped at 2** | Prevents runaway cost; after 2 failures the system is honest about the gap rather than silent |
| **No signup wall to generate first plan** | Directly addresses the competitor weakness cited in PRD §1.3; trust is built by showing value before asking for commitment |
| **Floating nudge input (not a modal)** | Keeps the full itinerary visible while refining; modal would lose context; inline edit was considered but too granular |

---

## 15. Component Checklist (Implementation Reference)

Use this to confirm all components are built before a screen is considered complete.

### Screen 1 — Landing + Parsing
- [ ] TopNavBar (desktop) + BottomNavBar (mobile)
- [ ] Hero split layout (photo left, input right)
- [ ] Mobile headline overlay on photo
- [ ] Hero text input (border-bottom only, auto-resize)
- [ ] Orchestrator section with parsing status indicator
- [ ] Entity chips with `animate-extracting` + staggered delay
- [ ] Chip locked state transition (`✓ Locked`)
- [ ] "+ Add parameter" dashed chip
- [ ] "Confirm & Plan" primary CTA
- [ ] Input disabled state during parsing

### Screen 2 — Multi-Agent Streaming
- [ ] Minimal nav (logo + account only)
- [ ] "Crafting Itinerary" header
- [ ] Agent Activity left panel (3 agents + Review)
- [ ] Per-agent status dots, percentage, status text
- [ ] Review Agent pending card with loading bar
- [ ] Skeleton day cards with shimmer + `agent-writing` border
- [ ] Logistics Stream right panel (route rows)
- [ ] Live Budget Ticker right panel (animated bars)
- [ ] Review pass → transition to Screen 3
- [ ] Repair loop UI (if applicable)

### Screen 3 — Verified Itinerary
- [ ] Full nav restored
- [ ] Trip header (title, description, estimated total)
- [ ] Map component (grayscale → color on hover)
- [ ] Budget Breakdown Card (category bars)
- [ ] Budget Alert component (terracotta) with swap CTA
- [ ] Review Verdict Banner (pass / honest gap)
- [ ] "The Itinerary" masonry section heading
- [ ] Day cards (variable aspect, grayscale photo, gradient overlay)
- [ ] Day number + title overlay on gradient
- [ ] Crowd/confidence tag on photo
- [ ] Timeline slot system (morning/afternoon/evening)
- [ ] Per-slot rationale icon (🧠 trigger)
- [ ] Skeptic Sidebar (dark overlay, slide-in, all 4 nav items)
- [ ] Sidebar backdrop overlay (closes on click)
- [ ] Floating Nudge Input (fixed bottom-right)
- [ ] Mobile bottom nav active state ("Active Plan")

---

## 16. Delivery CTA Banner (V1)

Appears in the verified itinerary view after `plan_complete` (triggered by the `DeliveryRequestEvent` SSE event). Persists until the user acts or skips.

### 16.1 Layout

```
┌──────────────────────────────────────────────────────────────┐
│  📨  SEND YOUR ITINERARY                            SKIP →   │
│  Get this plan in your inbox or on Telegram.                 │
│  [ EMAIL ME THIS PLAN ]  [ SEND TO TELEGRAM ]               │
└──────────────────────────────────────────────────────────────┘
```

**Tailwind classes:**
```
border border-primary/20 bg-surface-white p-stack-lg
flex items-center justify-between gap-stack-md
```

### 16.2 State Transitions

| State | Display |
|:---|:---|
| **Default** | Both buttons + "SKIP →" link |
| **Email button clicked** | Inline email input (same style as Hero Text Input) + "SEND" CTA |
| **Telegram button clicked** | Instruction text: "Open @voyagerai_mcp_bot on Telegram and type /start — then paste your plan ID here" + input field |
| **Submitted** | Replace buttons with `"✓ Delivery queued — check your inbox/Telegram shortly"` in sage-safe (#4A6741) |
| **Error** | `"Delivery failed. Try again?"` in terracotta-alert (#C84C32) |
| **Skip clicked** | Banner dismissed (display: none) |

### 16.3 Design Constraints

- Zero border-radius on the banner and all inputs (consistent with global `border-radius: 0 !important`)
- Buttons use the same style as the primary CTA button: `bg-primary text-surface text-label-caps tracking-widest px-6 py-3`
- "SKIP →" is `text-on-surface-variant text-sm underline cursor-pointer`
- Banner should NOT auto-dismiss — it stays until the user explicitly skips or submits
- On mobile: stack buttons vertically

---

## 17. Email Template Design Guide (V1)

The email template (`email_html.jinja2`) must use inline CSS only — no `<style>` blocks or external stylesheets. Email clients (especially Outlook) strip `<style>` tags.

### 17.1 Token → Email CSS Mapping

| Design System Token | Value | Email-safe CSS |
|:---|:---|:---|
| `surface` | `#fdf8f8` | `background-color: #fdf8f8` |
| `primary` | `#000000` | `color: #000000; border-color: #000000` |
| `sage-safe` | `#4A6741` | `color: #4A6741` |
| `terracotta-alert` | `#C84C32` | `color: #C84C32` |
| `on-surface-variant` | `#444748` | `color: #444748` |
| `on-surface-low-emphasis` | `#76797a` | `color: #76797a` |
| Instrument Serif (headline) | — | `font-family: Georgia, 'Times New Roman', serif; font-style: italic` |
| Inter (body) | — | `font-family: Arial, Helvetica, sans-serif` |

### 17.2 Layout Rules (Email-Safe)

- Use `<table>` for all multi-column layouts — no `display: flex` or `display: grid`
- Use `width="600"` on the outer wrapper table (max-width 600px for email compatibility)
- All colors are inline (`style="color: #000000"`) — never via class names
- No CSS variables — expand to hex values inline

### 17.3 Email Section Structure

```
[HEADER BAND: #fdf8f8 background]
  Wordmark: "VOYAGER AI" in Arial 12px uppercase letter-spacing: 3px
  Headline: "Your Japan Itinerary is Ready" in Georgia italic 32px #000

[TRIP SUMMARY BOX: 1px #000 border, #fdf8f8 background, 24px padding]
  📍 Japan · 5 Days · Tokyo + Kyoto
  💰 Est. Total: $2,650 / $3,000 ceiling
  ✅ Plan Verified (Score: 91/100)

[BUDGET BREAKDOWN: <table> with 4px bar divs]
  Stay        ████████████  $720
  Transport   ██████        $260
  Food        ██████████    $600
  Activities  ████          $450
  Buffer      ████          $220
  ─────────────────────────────
  ESTIMATED   ████████████  $2,650

[DAY-BY-DAY: one <table> per day]
  DAY 1 — TOKYO ARRIVAL  (Arial 11px uppercase, letter-spacing: 2px, #000)
  ● Morning: Check into Asakusa hotel (~$120/night est.)
  ● Afternoon: Yanaka Ginza Food Street [Low Crowds ✓] · ~$25 est.
               Why: Food preference + local neighbourhood
  ● Evening: Omakase at Ryugin · ~$80 est.

[STAY & TRANSPORT: <table>]
  🏨 Where You'll Stay
  Tokyo — Asakusa · 2 nights · ~$120/night
  Kyoto — Higashiyama · 3 nights · ~$160/night

  🚄 Getting Around
  Day 3: Tokyo → Kyoto · Shinkansen · ~$95
  Book in advance. Nozomi is fastest (not covered by JR Pass).

[CAVEATS BOX: #fff3cd background (amber, email-safe), 16px padding]
  ⚠ All prices are estimates — confirm before booking.

[CTA BUTTON: full-width centered table cell]
  [  VIEW YOUR FULL ITINERARY ONLINE →  ]
  background: #000; color: #fdf8f8; Arial 11px uppercase; letter-spacing: 2px; padding: 16px 32px

[FOOTER: #76797a text, Arial 11px]
  You received this because you requested delivery of your Voyager AI itinerary.
  Privacy Policy · Unsubscribe
```

### 17.4 Budget Bar (Email-Safe HTML)

```html
<!-- No flex/grid — use nested divs with explicit widths -->
<table width="100%" cellpadding="0" cellspacing="0" border="0">
  <tr>
    <td width="90" style="font-family: Arial, Helvetica, sans-serif; font-size: 12px;
                          color: #444748; padding-right: 12px;">Stay</td>
    <td>
      <div style="height: 4px; background-color: #e5e2e1;">
        <div style="height: 4px; background-color: #000000; width: 32%;"></div>
      </div>
    </td>
    <td width="60" style="font-family: Arial, Helvetica, sans-serif; font-size: 12px;
                           color: #000000; text-align: right; padding-left: 12px;">$720</td>
  </tr>
</table>
```

Width percentage = `(category_amount / estimated_total) * 100`.

---

## 18. Telegram Formatting Guide (V1)

### 18.1 MarkdownV2 Requirements

Telegram's MarkdownV2 parse mode requires that certain characters be escaped with a backslash when they appear in dynamic content. The `escape_mdv2()` utility (in `/telegram_bot/formatters/itinerary.py`) escapes all of these:

```
_ * [ ] ( ) ~ ` # + - = | { } . !
```

All user-supplied content (city names, place names, prices, rationale text) must pass through `escape_mdv2()` before being included in any message. Static template text (emoji, ✅, ⚠️) does not need escaping.

### 18.2 Emoji Conventions

| Content | Emoji |
|:---|:---|
| Day header | 📅 |
| Morning slot | ☀️ |
| Afternoon slot | 🌤 |
| Evening slot | 🌙 |
| Budget / cost | 💰 |
| Plan verified | ✅ |
| Warning / caveat | ⚠️ |
| Hotel / stay | 🏨 |
| Transport | 🚄 |
| Destination / trip title | Country flag or 🗾 for Japan |
| Generating / loading | ⏳ |
| Agent complete | ✅ |
| Agent pending | ⬜ |
| Agent repair | 🔁 |

### 18.3 Crowd Tag Rendering

Low crowd: `\[Low Crowds ✓\]` (escaped brackets; ✓ does not need escaping)  
High crowd: `\[Popular — busy\]`  
Off-peak note: `_Visit before 7am to avoid tour groups_` (italic, MarkdownV2 escaped underscore around italics)

### 18.4 Message Splitting Rules

Telegram's limit is 4096 characters per message. The bot uses 4000 as the safety threshold.

Split at these boundaries in priority order:
1. Between days (always split at day boundaries if the message exceeds 4000 chars)
2. Between time slots within a day (morning | afternoon | evening)
3. Never split mid-sentence or mid-block

Message sequence for a standard 5-day itinerary:
```
Message 1:  Trip header + budget summary + review verdict
Messages 2–6: One per day (or split if a day > 4000 chars)
Message N:  Stay plan + transport plan
Message N+1: Caveats + refinement prompt examples
Message N+2: [PDF document via send_document()]
```

For trips > 14 days producing > 20 messages:
1. First condense by combining shorter days (if `len(day_a) + len(day_b) ≤ 4000`)
2. If still > 20 messages: days 11+ are summarized in a single "Days 11–N Summary" message
3. PDF is always sent regardless of message count

### 18.5 Progress Message Format

Edited in-place during plan generation (2-second debounce to stay under the 20 edits/minute rate limit):

```
🗾 *Planning your Japan trip\.\.\.*

AGENTS
✅ Orchestrator — Parsing complete
⏳ Destination Research — Finding hidden gems\.\.\. \(75%\)
⏳ Logistics — Optimizing rail routes\.\.\. \(40%\)
⏳ Budget — Validating seasonal rates\.\.\. \(20%\)
⬜ Review — Waiting\.\.\.

LIVE BUDGET
Stay: ~\$240/night
Transport: \$45 \(Narita Express\)
```

On completion: header changes to `✅ Plan ready\!` and all agent rows show ✅.
