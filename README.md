# Voyager AI — Multi-Agent Travel Planner

> Type a one-line travel brief. Get a complete, constraint-respecting, day-by-day itinerary in under 60 seconds.

Voyager AI is a **verification-first multi-agent system** that converts a free-text travel brief into a trustworthy itinerary that actually respects your budget, avoids tourist traps, and holds together across multiple cities.

**The wedge:** Every major AI travel planner today ignores budget filters, recommends crowded landmarks for "quiet" trips, and loses coherence on multi-day routes. Voyager uses a parallel multi-agent architecture with a dedicated **Review agent** that blocks delivery until all hard constraints pass — making constraint satisfaction the core product promise, not a nice-to-have.

---

## Demo

```
> "Plan a 5-day trip to Japan. Tokyo + Kyoto. $2,500 budget. Love food and temples, hate crowds."

Orchestrator → [Destination Research | Logistics | Budget] → Review gate → Itinerary
                          (all three run in parallel)              ↓
                                                         ✓ Budget: $2,480 / $2,500
                                                         ✓ Duration: 5 days
                                                         ✓ Cities: Tokyo + Kyoto
                                                         ✓ Preferences: temples, ramen, off-peak spots
```

---

## Architecture

```
User Brief (web / Telegram / MCP)
        │
        ▼
  Orchestrator Agent
        │
        ├──► Destination Research Agent  ─┐
        ├──► Logistics Agent              ├── (run in parallel, Groq LLM)
        └──► Budget Agent                ─┘
                                          │
                                          ▼
                              Review / Verification Gate
                              (rejects plan if constraints fail → triggers repair)
                                          │
                                          ▼
                Itinerary → Web UI / PDF / Email / Telegram / MCP
```

### Services

| Service | Stack | Port |
|---|---|---|
| API | FastAPI + Uvicorn | 8000 |
| Frontend | React 18 + Vite + TypeScript + Tailwind | 5173 (dev) / 80 (prod) |
| Telegram Bot | python-telegram-bot | 8443 |
| PostgreSQL | Postgres 16 | 5432 |
| Redis | Redis 7 (SSE state + FSM + cache) | 6379 |

---

## Features

### Core (MVP — fully implemented)
- **Natural-language brief parsing** — duration, cities, budget, preferences, avoidances extracted automatically
- **Parallel multi-agent generation** — Destination Research, Logistics, and Budget agents run concurrently
- **Verification gate** — Review agent validates every constraint before delivery; auto-repairs on failure
- **Live streaming** — Server-Sent Events (SSE) surface per-agent progress in real time; polling fallback on reconnect
- **Map view** — GeoJSON day-by-day map with React Leaflet
- **PDF export** — Full itinerary PDF with `fpdf2`
- **Share link** — Read-only shareable itinerary URLs
- **Saved plans** — localStorage-persisted plan history
- **Refinement** — Nudge the plan post-generation (adjust budget, swap city, change preference)
- **Affiliate click tracking** — Booking/OTA link attribution logged per item

### Channel Delivery (Phase 1 — implemented, production pending)
- **Email delivery** — Resend API; PDF attachment + web link
- **Telegram bot** (`@voyagerai_mcp_bot`) — Full planning workflow via chat; live progress messages; FSM state in Redis
- **MCP server** — 5 tools exposed via stdio (Claude Desktop) and HTTP/SSE (Claude.ai); `plan_trip`, `get_plan_status`, `get_itinerary`, `refine_plan`, `request_delivery`

### Extended (Phase 2 — code paths present, production incomplete)
- Group collaboration (invites, proposals, cost split)
- Multilingual itineraries (translation endpoint)
- Origin flights + visa checks (Amadeus stub)
- In-trip mode (mobile view, weather, replan)
- B2B API keys (tier-based access)
- OTA live pricing adapters

---

## Quickstart

### Option A: Docker Compose (recommended)

```bash
git clone https://github.com/md-ammar-97/Voyager_AI.git
cd Voyager_AI

# Configure secrets
cp backend/.env.example backend/.env
# Edit backend/.env — minimum required:
#   GROQ_API_KEY=gsk_...
#   SEARCH_API_KEY=...
#   MAPS_API_KEY=...
#   RESEND_API_KEY=re_...

# Start everything
docker-compose up --build
```

Open `http://localhost:5173` — the landing screen loads immediately.  
API: `http://localhost:8000` | Docs: `http://localhost:8000/docs`

> **First run:** Set `TOOL_ADAPTER=mock` in `backend/.env` to use the `MockToolAdapter` and generate plans without live provider API keys.

### Option B: Local Development

**Backend**

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1 | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Start Postgres + Redis via Docker
docker-compose up -d postgres redis

# Apply migrations
alembic upgrade head

# Start API
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**Frontend**

```bash
cd frontend
npm install
npm run dev   # http://localhost:5173
```

**Telegram Bot (optional)**

```bash
cd telegram_bot
pip install -r requirements.txt
python bot.py   # defaults to long-polling in dev (no webhook URL needed)
```

---

## Environment Variables

All configuration lives in `backend/.env` (copied from `backend/.env.example`).

| Variable | Required | Description |
|---|---|---|
| `GROQ_API_KEY` | Yes | Primary LLM (llama-3.3-70b-versatile) |
| `CEREBRAS_API_KEY` | No | Secondary LLM fallback |
| `SEARCH_API_KEY` | Yes | Web search for Destination Research |
| `MAPS_API_KEY` | Yes | Places lookup + GeoJSON map |
| `RESEND_API_KEY` | Yes | Email delivery |
| `TELEGRAM_BOT_TOKEN` | Yes (bot) | Telegram bot auth |
| `DATABASE_URL` | Yes | PostgreSQL connection string |
| `REDIS_URL` | Yes | Redis connection string |
| `TOOL_ADAPTER` | Yes | `mock` (dev/CI) or `live` (production) |
| `HOTEL_API_KEY` | No | Live hotel pricing (Phase 1) |
| `OPEN_EXCHANGE_RATES_APP_ID` | No | FX rate lookup |
| `PEXELS_API_KEY` | No | Day card images |

See [docs/deployment.md](docs/deployment.md) for the full reference including frontend and bot env vars.

---

## Project Structure

```
Voyager_AI/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entry point
│   │   ├── agents/                  # Orchestrator, Destination, Logistics, Budget, Review
│   │   ├── api/v1/                  # Plans, events, group, in-trip, B2B routes
│   │   ├── api/mcp/                 # MCP tools + OpenAPI patch
│   │   ├── delivery/                # Email, PDF, Telegram delivery service
│   │   ├── db/                      # SQLAlchemy models + Alembic migrations (001–015)
│   │   └── storage/                 # Redis state management
│   ├── tests/                       # Contract + smoke tests
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── pages/                   # Landing, Streaming, Itinerary, SavedPlans
│   │   ├── components/              # NavBar, MapView, DeliveryBanner, MCPSetupModal, …
│   │   ├── hooks/usePlanStream.ts   # SSE consumer
│   │   └── types/plan.ts            # Full TypeScript types
│   ├── package.json
│   ├── vite.config.ts
│   └── Dockerfile
├── telegram_bot/
│   ├── bot.py
│   ├── handlers/                    # start, brief, planning, delivery, errors
│   ├── fsm/                         # ConversationState + Redis FSM storage
│   ├── formatters/itinerary.py      # MarkdownV2 + message splitting
│   └── Dockerfile
├── mcp/
│   └── server_stdio.py              # Claude Desktop stdio entry point
├── evals/
│   ├── eval_runner.py               # 50-case offline eval suite (98% pass rate)
│   └── cases/                       # 50 JSON eval cases
├── scripts/
│   ├── benchmark_release.py         # Latency + cost release gate
│   └── validate_openapi.py          # OpenAPI 3.1 + ChatGPT compatibility check
├── k8s/                             # Kubernetes manifests (api, frontend, bot, postgres, redis)
├── .github/workflows/ci.yml         # CI: lint → test → eval → benchmark → OpenAPI
├── docker-compose.yml
└── docs/
    ├── PRD.md
    ├── architecture.md
    ├── implementation.md
    ├── deployment.md                # Full deployment guide (this doc's companion)
    ├── data_model.md
    ├── testing.md
    ├── ai_evals.md
    └── edgecases.md
```

---

## Testing

```bash
# Offline eval suite (50 cases, ~2s total with mock LLM)
python -m evals.eval_runner --offline --report
# Target: ≥90% constraint pass rate | Current: 98.0% (49/50)

# Backend unit + contract tests
cd backend && python -m pytest tests/ -q

# Latency + cost benchmark
python scripts/benchmark_release.py --offline --runs 10 --report
# Gates: p50 <60s, p95 <120s, median cost <$0.80/plan

# Frontend
cd frontend && npm run test        # Vitest unit tests
cd frontend && npm run type-check  # TypeScript check
cd frontend && npm run lint        # ESLint
```

---

## CI/CD

GitHub Actions runs six parallel jobs on every push and PR:

| Job | Tool | Gate |
|---|---|---|
| Backend lint | Ruff | Zero violations |
| Frontend build | Vite + TypeScript | No errors, 0 vulnerabilities |
| Backend tests | pytest | 100% pass |
| Eval suite | eval_runner | ≥90% constraint pass |
| Benchmark | benchmark_release | p50 <60s, cost <$0.80 |
| OpenAPI | validate_openapi | Valid 3.1 + ChatGPT-compatible |

All six must be green before a merge to `main`.

---

## Deployment

For Docker Compose, Kubernetes, CI/CD setup, environment variable reference, database migrations, production hardening, and monitoring — see the full guide:

**[docs/deployment.md](docs/deployment.md)**

---

## MCP Integration (Claude Desktop / Cursor / Claude Code)

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "voyager-ai": {
      "command": "python",
      "args": ["-m", "mcp.server_stdio"],
      "cwd": "/path/to/Voyager_AI",
      "env": {
        "VOYAGER_API_BASE_URL": "http://localhost:8000"
      }
    }
  }
}
```

Available tools: `plan_trip`, `get_plan_status`, `get_itinerary`, `refine_plan`, `request_delivery`

---

## Release Status

| Metric | Target | Current |
|---|---|---|
| Eval constraint pass rate | ≥90% | **98.0%** (49/50) |
| Offline p50 latency | <60s | **862ms** (mock) |
| Median cost/plan | <$0.80 | **$0.00** (mock — live TBD) |
| npm vulnerabilities | 0 | **0** |
| Ruff lint violations | 0 | **0** |

> Offline benchmarks use the `MockToolAdapter`. Live provider measurements are pending production deployment with real API keys.

---

## Docs

| Document | Description |
|---|---|
| [PRD.md](docs/PRD.md) | Product requirements, goals, non-goals |
| [architecture.md](docs/architecture.md) | System design, agent patterns, data flow |
| [implementation.md](docs/implementation.md) | Phase-by-phase build roadmap |
| [deployment.md](docs/deployment.md) | Full deployment guide (local → Docker → K8s) |
| [data_model.md](docs/data_model.md) | Database schema, API contracts, Pydantic models |
| [design_system.md](docs/design_system.md) | UI tokens, component library, design decisions |
| [testing.md](docs/testing.md) | Test strategy, smoke tests, scenario coverage |
| [ai_evals.md](docs/ai_evals.md) | Eval framework, 50-case suite, quality metrics |
| [edgecases.md](docs/edgecases.md) | 60+ edge cases (P0/P1) and handling decisions |

---

## Tech Stack

**Backend:** Python 3.11 · FastAPI · Pydantic v2 · SQLAlchemy · asyncpg · Redis · Groq SDK · httpx · fpdf2 · Alembic · Uvicorn

**Frontend:** React 18 · Vite 8 · TypeScript · Tailwind CSS 3 · React Leaflet 4 · React Router

**Bot:** python-telegram-bot (async) · Redis FSM

**Infrastructure:** Docker · Docker Compose · Kubernetes · GitHub Actions · PostgreSQL 16 · Redis 7

**LLMs:** Groq `llama-3.3-70b-versatile` (primary) · `llama-3.1-8b-instant` (fast tier) · Cerebras (optional fallback)
