# Deployment Guide — Voyager AI (Multi-Agent Travel Planner)

**Last updated:** June 2026  
**System:** Multi-agent AI travel planning system  
**Stack:** FastAPI · React/Vite · PostgreSQL · Redis · Docker · Kubernetes  

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Prerequisites](#2-prerequisites)
3. [Environment Variables Reference](#3-environment-variables-reference)
4. [Local Development Setup](#4-local-development-setup)
5. [Docker Compose Deployment](#5-docker-compose-deployment)
6. [Kubernetes Deployment](#6-kubernetes-deployment)
7. [CI/CD Pipeline](#7-cicd-pipeline)
8. [Database Migrations](#8-database-migrations)
9. [MCP Server Setup](#9-mcp-server-setup)
10. [Telegram Bot Deployment](#10-telegram-bot-deployment)
11. [Production Hardening Checklist](#11-production-hardening-checklist)
12. [Monitoring & Alerting](#12-monitoring--alerting)
13. [Pre-Release Gates](#13-pre-release-gates)
14. [Troubleshooting](#14-troubleshooting)

---

## 1. Architecture Overview

Voyager AI converts a free-text travel brief into a constraint-respecting, day-by-day itinerary using a **supervisor-worker multi-agent pattern**:

```
User Brief
    │
    ▼
Orchestrator (FastAPI endpoint, SSE stream out)
    │
    ├─► Destination Research Agent  (parallel, Groq frontier)
    ├─► Logistics Agent             (parallel, Groq frontier)
    ├─► Budget Agent                (parallel, Groq frontier)
    │
    ▼
Review / Verification Gate (blocks delivery on constraint failure)
    │
    ▼
Itinerary → PDF / Email / Telegram / Web / MCP
```

**Service topology:**

| Service | Technology | Port |
|---|---|---|
| API (backend) | FastAPI + Uvicorn | 8000 |
| Frontend | React 18 + Vite → Nginx | 5173 (dev) / 80 (prod) |
| Telegram Bot | python-telegram-bot | 8443 (webhook) |
| PostgreSQL | Postgres 16 | 5432 |
| Redis | Redis 7 | 6379 |

**Cross-service communication:** All services share the `voyager` Docker / K8s network. The bot calls the API via `http://api:8000` (internal DNS). The frontend is served behind Nginx which proxies `/api/` to the backend.

---

## 2. Prerequisites

### 2.1 Required Software

| Tool | Version | Purpose |
|---|---|---|
| Python | 3.11+ | Backend, bot, scripts, evals |
| Node.js | 18+ | Frontend build |
| npm | 9+ | Frontend package management |
| Docker | 24+ | Container runtime |
| Docker Compose | 2.20+ | Local stack orchestration |
| Git | Any | Source control |
| PostgreSQL client (`psql`) | 16+ | Manual migrations / debug |

**Optional:**
- `kubectl` 1.27+ — Kubernetes deployments
- `helm` 3.12+ — If using Helm charts
- `ngrok` / `cloudflared` — Telegram webhook tunneling in local dev

### 2.2 Required API Keys

Every key marked **required** must be present for plan generation to work. Keys marked **optional** enable specific features but the system degrades gracefully without them.

| Key | Required | Feature |
|---|---|---|
| `GROQ_API_KEY` | **Required** | Primary LLM (llama-3.3-70b-versatile) |
| `CEREBRAS_API_KEY` | Optional | Secondary LLM provider / fallback |
| `SEARCH_API_KEY` | **Required** | Web search during Destination Research |
| `MAPS_API_KEY` | **Required** | Places lookup, GeoJSON for map view |
| `HOTEL_API_KEY` | Optional | Live hotel pricing (Phase 1+) |
| `OPEN_EXCHANGE_RATES_APP_ID` | Optional | FX rate lookup for multi-currency budgets |
| `PEXELS_API_KEY` | Optional | Day card images on frontend |
| `RESEND_API_KEY` | **Required** | Email itinerary delivery |
| `TELEGRAM_BOT_TOKEN` | **Required** (bot only) | Bot authentication |
| `TELEGRAM_WEBHOOK_SECRET_TOKEN` | **Required** (webhook mode) | Webhook signature verification |

### 2.3 Minimum Hardware

| Environment | CPU | RAM | Storage |
|---|---|---|---|
| Local dev (Docker Compose) | 2 vCPU | 4 GB | 10 GB |
| Production (single node) | 4 vCPU | 8 GB | 50 GB |
| Production (k8s, HA) | 8 vCPU total | 16 GB total | 100 GB + PVC |

---

## 3. Environment Variables Reference

### 3.1 Backend (`backend/.env`)

Copy `backend/.env.example` → `backend/.env` and fill every required value.

```env
# ─── LLM ───────────────────────────────────────────────────────────────────
GROQ_API_KEY=gsk_...                              # required
CEREBRAS_API_KEY=                                  # optional fallback LLM

# ─── Database ───────────────────────────────────────────────────────────────
DATABASE_URL=postgresql://voyager:voyager@localhost:5432/voyager
REDIS_URL=redis://localhost:6379/0

# ─── External Tools ─────────────────────────────────────────────────────────
SEARCH_API_KEY=                                    # required
MAPS_API_KEY=                                      # required
HOTEL_API_KEY=                                     # optional (Phase 1)
OPEN_EXCHANGE_RATES_APP_ID=                        # optional (FX rates)
PEXELS_API_KEY=                                    # optional (day images)
AMADEUS_CLIENT_ID=                                 # optional (Phase 2 flights)
AMADEUS_CLIENT_SECRET=                             # optional (Phase 2 flights)

# ─── Delivery ───────────────────────────────────────────────────────────────
RESEND_API_KEY=re_...                              # required for email
TELEGRAM_BOT_TOKEN=                                # required for bot delivery

# ─── App Config ─────────────────────────────────────────────────────────────
FRONTEND_BASE_URL=http://localhost:5173
API_BASE_URL=http://localhost:8000
TOOL_ADAPTER=mock                                  # 'mock' | 'live'
DEPLOYMENT_ENV=development                         # 'development' | 'production'

# ─── B2B / Partner (optional) ───────────────────────────────────────────────
PARTNER_ADMIN_TOKEN=                               # secret for API key issuance
```

> **`TOOL_ADAPTER`:** Set to `mock` during local dev / CI — the `MockToolAdapter` returns plausible canned responses so you don't need live provider API keys. Switch to `live` in staging/production.

### 3.2 Frontend (`.env.local` in `frontend/`)

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_GOOGLE_MAPS_API_KEY=                          # same value as MAPS_API_KEY
```

### 3.3 Telegram Bot (`backend/.env` for Compose)

```env
TELEGRAM_BOT_TOKEN=                                # same as backend
TELEGRAM_BOT_USERNAME=voyagerai_mcp_bot
VOYAGER_API_BASE_URL=http://localhost:8000         # Compose overrides to http://api:8000
REDIS_URL=redis://localhost:6379/0                 # Compose overrides to redis://redis:6379/0
TELEGRAM_WEBHOOK_URL=                              # https://bot.example.com/webhook (prod only)
TELEGRAM_WEBHOOK_PATH=/webhook
TELEGRAM_WEBHOOK_SECRET_TOKEN=                     # required for webhook mode
```

The repository does not keep a separate `telegram_bot/.env.example`; Docker Compose loads `backend/.env` for both the API and bot, then overrides internal service URLs for container networking.

---

## 4. Local Development Setup

### 4.1 Clone & Copy Env Files

```bash
git clone <repo-url>
cd Multi_Agent_Travel_Planner

cp backend/.env.example backend/.env
# The Telegram bot reads backend/.env in Docker Compose.
# Edit backend/.env with your API keys.
```

### 4.2 Backend

```bash
cd backend

# Create virtual environment
python -m venv .venv

# Activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

**Key Python dependencies:**

| Package | Role |
|---|---|
| `fastapi` | REST API framework |
| `uvicorn` | ASGI server |
| `pydantic` | Type validation / settings |
| `sqlalchemy` + `asyncpg` | ORM + async PostgreSQL driver |
| `redis` (async) | State management, FSM storage |
| `groq` | Primary LLM SDK |
| `httpx` | Async HTTP client for tools |
| `fpdf2` | PDF generation |
| `python-telegram-bot` | Telegram delivery |
| `resend` | Email delivery |

### 4.3 Start Infrastructure (Postgres + Redis)

**Recommended: use Docker Compose for just the infrastructure:**

```bash
# From repo root
docker compose up -d postgres redis

# Wait for them to be healthy
docker compose ps
```

This starts:
- PostgreSQL 16 on `localhost:5432` (db: `voyager`, user: `voyager`, pass: `voyager`)
- Redis 7 on `localhost:6379`

### 4.4 Apply Database Migrations

```bash
cd backend

# Raw SQL migrations live in app/db/migrations and are applied by API startup.
# To apply manually from the backend directory in PowerShell:
Get-ChildItem app/db/migrations/*.sql | Sort-Object Name | ForEach-Object {
  Get-Content $_.FullName | docker compose exec -T postgres psql -U voyager -d voyager
}
```

### 4.5 Start Backend

```bash
cd backend

python -m uvicorn app.main:app \
  --host 0.0.0.0 \
  --port 8001 \
  --reload
```

Verify: `curl http://localhost:8001/health` → `{"status":"ok"}`  
API docs: `http://localhost:8001/docs`

### 4.6 Start Frontend

```bash
cd frontend
npm install
npm run dev
# Starts Vite dev server on http://localhost:5173
```

The Vite config proxies `/api/` → `http://localhost:8001`, so no CORS issues in dev.

### 4.7 Start Telegram Bot (Optional)

```bash
cd telegram_bot
pip install -r requirements.txt
cd ..
python -m telegram_bot.bot
```

For local webhook testing, expose the bot port with ngrok:

```bash
ngrok http 8443
# Set TELEGRAM_WEBHOOK_URL to the ngrok https URL plus /webhook in backend/.env
```

For simplicity in local dev, the bot defaults to **long-polling** if no webhook URL is set — no tunneling needed.

### 4.8 Smoke Test

```bash
# Test plan generation end-to-end
curl -X POST http://localhost:8001/api/v1/plans \
  -H "Content-Type: application/json" \
  -d '{"user_brief": "5 days Japan, temples and ramen, $2500 budget"}'
```

Expected response:

```json
{
  "request_id": "uuid-here",
  "constraints": { "duration_days": 5, "budget_usd": 2500, ... },
  "status": "pending"
}
```

Then stream the plan:

```bash
curl -N http://localhost:8001/api/v1/plans/{request_id}/stream
# SSE events: agent_start, agent_done, plan_complete
```

---

## 5. Docker Compose Deployment

### 5.1 Quick Start

```bash
# From repo root
docker compose up --build
```

This builds and starts all five services:

| Service | Internal DNS | External Port |
|---|---|---|
| `api` | `api:8000` | `localhost:8000` |
| `frontend` | `frontend:80` | `localhost:5173` |
| `telegram_bot` | `telegram_bot:8443` | `localhost:8443` |
| `postgres` | `postgres:5432` | `localhost:5432` |
| `redis` | `redis:6379` | `localhost:6379` |

All services communicate over the `voyager` bridge network.

### 5.2 Environment Variable Injection

In Compose, secrets are injected via the `env_file` directive (reads `backend/.env`) and can be overridden with explicit `environment:` keys. For production, replace file-based secrets with **Docker Secrets** or your cloud secrets manager.

### 5.3 Persistent Volumes

```yaml
volumes:
  postgres_data:   # Persists /var/lib/postgresql/data
  redis_data:      # Persists /data (RDB snapshots every 60s)
```

> **Warning:** `docker compose down -v` destroys these volumes. Use `docker compose down` (without `-v`) to stop without losing data.

### 5.4 Health Checks & Startup Order

The Compose file enforces the following startup order via `depends_on + condition: service_healthy`:

```
postgres (healthy) ─┐
                    ├─► api (healthy) ─► telegram_bot
redis    (healthy) ─┘
                    └─► frontend
```

Health check commands:

- **postgres:** `pg_isready -U voyager` (every 5s, 10 retries → 50s timeout)
- **redis:** `redis-cli ping` (every 5s, 10 retries)
- **api:** `curl -f http://localhost:8000/health`

### 5.5 Useful Commands

```bash
# View live logs
docker compose logs -f api
docker compose logs -f telegram_bot

# Rebuild a single service
docker compose build --no-cache api
docker compose up -d api

# Shell into a running container
docker compose exec api bash

# Apply migrations inside container
docker compose exec postgres psql -U voyager -d voyager -c "\dt"

# Stop everything (keep volumes)
docker compose down

# Stop and wipe volumes (fresh start)
docker compose down -v
```

### 5.6 Production Docker Compose Adjustments

Before using Compose in production, make these changes:

1. **Remove port exposure** for postgres and redis (internal access only):
   ```yaml
   # Remove or comment out:
   # ports:
   #   - "5432:5432"
   ```

2. **Set restart policy:**
   ```yaml
   restart: always   # not 'unless-stopped'
   ```

3. **Switch `TOOL_ADAPTER=live`** in environment vars.

4. **Set `DEPLOYMENT_ENV=production`**.

5. **Use a reverse proxy (nginx/Caddy/Traefik)** in front of the `api` and `frontend` services with TLS termination.

---

## 6. Kubernetes Deployment

### 6.1 Prerequisites

- Kubernetes 1.27+ cluster (EKS, GKE, AKS, or `kind`/`minikube`)
- `kubectl` configured with cluster access
- Container registry (ECR / GCR / Docker Hub) with push access
- Persistent volume provisioner (EBS / GCS / NFS / local-path)
- `metrics-server` installed for HPA (Horizontal Pod Autoscaling)

### 6.2 Namespace & Context

```bash
kubectl create namespace voyager
kubectl config set-context --current --namespace=voyager
```

### 6.3 Build & Push Images

```bash
export REGISTRY=your-registry.io/voyager
export TAG=$(git rev-parse --short HEAD)

docker build -t $REGISTRY/api:$TAG ./backend
docker build -t $REGISTRY/frontend:$TAG ./frontend
docker build -t $REGISTRY/telegram-bot:$TAG ./telegram_bot

docker push $REGISTRY/api:$TAG
docker push $REGISTRY/frontend:$TAG
docker push $REGISTRY/telegram-bot:$TAG
```

Update image tags in the K8s manifests before applying.

### 6.4 Secrets

Secrets in `k8s/secrets.yaml` use base64-encoded values. Populate them before deploying:

```bash
# Encode a value
echo -n "gsk_yourgroqkey" | base64

# Apply the filled secrets file
kubectl apply -f k8s/secrets.yaml
```

`secrets.yaml` structure:

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: voyager-env
  namespace: voyager
type: Opaque
data:
  GROQ_API_KEY: <base64>
  DATABASE_URL: <base64>
  REDIS_URL: <base64>
  SEARCH_API_KEY: <base64>
  MAPS_API_KEY: <base64>
  RESEND_API_KEY: <base64>
  TELEGRAM_BOT_TOKEN: <base64>
  TELEGRAM_WEBHOOK_SECRET_TOKEN: <base64>
  # ... all 18 secrets
```

> **Better practice in production:** Use AWS Secrets Manager + External Secrets Operator, or GCP Secret Manager + Workload Identity, instead of embedding base64 in YAML.

### 6.5 Deploy in Order

```bash
# 0. Namespace
kubectl apply -f k8s/namespace.yaml
kubectl config set-context --current --namespace=voyager

# 1. Stateful infrastructure
kubectl apply -f k8s/infra/postgres.yaml
kubectl wait --for=condition=Ready pod -l app=postgres --timeout=300s

kubectl apply -f k8s/infra/redis.yaml
kubectl wait --for=condition=Ready pod -l app=redis --timeout=300s

# 2. Shared configuration
kubectl apply -f k8s/configmap.yaml

# 3. Application services
kubectl apply -f k8s/api/deployment.yaml
kubectl apply -f k8s/api/service.yaml
kubectl wait --for=condition=Ready pod -l app=api --timeout=300s

kubectl apply -f k8s/frontend/deployment.yaml
kubectl apply -f k8s/frontend/service.yaml

kubectl apply -f k8s/telegram-bot/deployment.yaml
kubectl apply -f k8s/telegram-bot/service.yaml

# 4. External routing
kubectl apply -f k8s/ingress.yaml
```

Raw SQL migrations live in `backend/app/db/migrations` and are applied during API startup, so the current manifests do not include a separate migration Job.

### 6.6 Internal DNS

| Service | Internal hostname |
|---|---|
| PostgreSQL | `postgres.voyager.svc.cluster.local:5432` |
| Redis | `redis.voyager.svc.cluster.local:6379` |
| API | `api.voyager.svc.cluster.local:8000` |
| Frontend | `frontend.voyager.svc.cluster.local:80` |

### 6.7 Ingress (External Access)

Use an Ingress controller (nginx-ingress or AWS ALB) to expose the frontend and API:

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: voyager-ingress
  namespace: voyager
  annotations:
    nginx.ingress.kubernetes.io/proxy-read-timeout: "180"
    nginx.ingress.kubernetes.io/proxy-send-timeout: "180"
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
spec:
  tls:
    - hosts: [app.example.com, api.example.com]
      secretName: voyager-tls
  rules:
    - host: app.example.com
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: frontend
                port:
                  number: 80
    - host: api.example.com
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: api
                port:
                  number: 8000
```

> **SSE timeout:** Plan generation uses Server-Sent Events and can run up to 120s. Set `proxy-read-timeout: "180"` in the Ingress to prevent premature disconnection.

### 6.8 Scaling

```bash
# Manual scale
kubectl scale deployment api --replicas=3

# Horizontal Pod Autoscaler (requires metrics-server)
kubectl autoscale deployment api \
  --min=1 --max=10 \
  --cpu-percent=70
```

**Recommended replica counts:**

| Service | Min | Max | Scale-on |
|---|---|---|---|
| api | 2 | 10 | CPU 70%, memory 80% |
| frontend | 2 | 5 | CPU 80% |
| telegram_bot | 1 | 3 | CPU 60% |
| postgres | 1 (StatefulSet) | — | Manual + read replicas |
| redis | 1 (StatefulSet) | — | Manual + Redis Cluster |

### 6.9 Pod Resource Requests & Limits

```yaml
# api deployment example
resources:
  requests:
    cpu: "500m"
    memory: "512Mi"
  limits:
    cpu: "2000m"
    memory: "2Gi"
```

### 6.10 Monitoring K8s State

```bash
# Pod status
kubectl get pods -n voyager -w

# Logs (with timestamps)
kubectl logs -f deployment/api -n voyager --timestamps

# Events (debugging crashes)
kubectl describe pod <pod-name> -n voyager

# Resource usage
kubectl top pods -n voyager
kubectl top nodes

# Rollout status
kubectl rollout status deployment/api -n voyager

# Roll back a broken deployment
kubectl rollout undo deployment/api -n voyager
```

---

## 7. CI/CD Pipeline

### 7.1 Workflow File

`.github/workflows/ci.yml` — triggers on every push and pull request.

### 7.2 Jobs (Run in Parallel)

**1. Backend Lint & Type-Check**
```bash
python -m ruff check backend/app backend/tests telegram_bot evals scripts
```
Fails if any Ruff violation exists.

**2. Frontend Lint, Type-Check & Build**
```bash
npm install
npm run lint
npm run type-check
npm run build    # Vite production build
npm audit        # Dependency vulnerability scan
```

**3. Backend Tests**
```bash
python -m pytest backend/tests -q
# Covers: API contract tests (in-process) + smoke tests (live server)
```

**4. Offline Eval Suite (Release Gate)**
```bash
python -m evals.eval_runner --offline --report
```
Gate: ≥90% constraint pass rate across 50 cases.

**5. OpenAPI Validation**
```bash
python scripts/validate_openapi.py --write dist/openapi.json
```
Validates the spec is valid OpenAPI 3.1 and ChatGPT-compatible.

**6. Benchmark (Release Gate)**
```bash
python scripts/benchmark_release.py --offline --runs 10 --report
```
Gates: p50 <60s, p95 <120s, median cost/plan <$0.80.

### 7.3 Release Gates Summary

All six jobs must pass before a merge to `main` or a deployment is triggered:

| Gate | Target | Blocking |
|---|---|---|
| Ruff lint | Zero violations | Yes |
| TypeScript build | No errors | Yes |
| Backend tests | 100% pass | Yes |
| Eval constraint pass rate | ≥90% | Yes |
| p50 latency | <60s | Yes |
| Median cost/plan | <$0.80 | Yes |

The frontend CI job uses `npm install`, matching the Docker deployment build. This avoids platform-specific optional native package lockfile failures from Vite/Rolldown while still honoring the pinned lockfile where possible.

### 7.4 On Success

After all gates pass (on `main` branch push):
1. Build Docker images tagged with commit SHA
2. Push to container registry
3. (Optional) Deploy to staging automatically
4. Production deploy requires manual approval gate in GitHub Actions

### 7.5 Running Checks Manually

```bash
# Lint
python -m ruff check backend/app

# Tests
cd backend && python -m pytest tests/ -v

# Evals
python -m evals.eval_runner --offline --report

# Benchmark
python scripts/benchmark_release.py --offline --runs 10 --report

# OpenAPI
python scripts/validate_openapi.py
```

---

## 8. Database Migrations

### 8.1 Migration Files

Migrations live in `backend/app/db/migrations/` numbered `001` through `015+` as raw SQL files. The FastAPI app applies them on startup via `app.db.connection.init_db()`.

### 8.2 Apply Migrations

**Local / Docker dev:**
```powershell
cd backend
Get-ChildItem app/db/migrations/*.sql | Sort-Object Name | ForEach-Object {
  Get-Content $_.FullName | docker compose exec -T postgres psql -U voyager -d voyager
}
```

**Docker Compose (one-time run):**
```powershell
docker compose exec postgres psql -U voyager -d voyager -c "\dt"
```

**Kubernetes (migration job before deployment):**
```bash
# Current manifests do not include a migration job.
# Run raw SQL against the target DB or let the API startup apply migrations.
kubectl logs deployment/api -n voyager --timestamps | grep database.initialized
```

### 8.3 Rolling Back

Raw SQL migrations currently do not have automatic down migrations. Rollbacks should restore from a database snapshot or use a hand-written corrective SQL migration.

### 8.4 Core Schema (Tables)

| Table | Purpose |
|---|---|
| `users` | Free/Pro tier, email, session tokens |
| `trip_requests` | Brief + parsed constraints |
| `itineraries` | `plan_state` JSONB (versioned) |
| `run_traces` | Distributed traces: latency, cost, quality per run |
| `booking_clicks` | Affiliate attribution (partner, item, click_id) |
| `delivery_requests` | Email/Telegram queue with retry state |
| `delivery_logs` | Per-attempt delivery logs |
| `group_collaborators` | Group planning invites and roles |
| `group_proposals` | Collaborative constraint edits + votes |
| `api_keys` | B2B API key management (hashed, tier-based) |
| `user_memory` | Preference profiles (Phase 1+) |
| `price_snapshots` | Historical provider pricing |
| `replan_events` | In-trip replan triggers |
| `translations` | Cached multilingual itineraries |

---

## 9. MCP Server Setup

Voyager AI exposes 5 MCP tools for use in Claude Desktop, Cursor, and Claude Code.

### 9.1 Available MCP Tools

| Tool | Description |
|---|---|
| `plan_trip` | Create a plan from a free-text brief |
| `get_plan_status` | Poll generation progress |
| `get_itinerary` | Retrieve final itinerary as plain text |
| `refine_plan` | Submit a refinement nudge |
| `request_delivery` | Queue email or Telegram delivery |

### 9.2 stdio Transport (Claude Desktop)

Add to `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`, Windows: `%APPDATA%\Claude\`):

```json
{
  "mcpServers": {
    "voyager-ai": {
      "command": "python",
      "args": ["-m", "mcp.server_stdio"],
      "cwd": "/path/to/Multi_Agent_Travel_Planner",
      "env": {
        "VOYAGER_API_BASE_URL": "http://localhost:8000"
      }
    }
  }
}
```

Start the backend first, then restart Claude Desktop.

### 9.3 HTTP/SSE Transport (Claude.ai / Remote)

When the backend is running, MCP HTTP endpoints are available at:

- `GET  /mcp/v1/sse` — SSE event stream
- `POST /mcp/v1/tools/call` — Tool invocation

These are used by the Claude.ai MCP integration or any HTTP-capable MCP client.

### 9.4 OpenAPI Compatibility

The backend auto-generates an OpenAPI 3.1 spec. Validate it (required for ChatGPT plugin / MCP compatibility):

```bash
python scripts/validate_openapi.py --write dist/openapi.json
cat dist/openapi.json | python -m json.tool  # Verify valid JSON
```

---

## 10. Telegram Bot Deployment

### 10.1 Modes

**Long-polling (local dev, simple):** No external URL needed. The bot polls Telegram servers.

```bash
cd telegram_bot
python -m telegram_bot.bot
# TELEGRAM_WEBHOOK_URL must be empty/unset for polling mode
```

**Webhook (production, required):** Telegram pushes updates to your server. Requires HTTPS.

```bash
# Set in backend/.env:
TELEGRAM_WEBHOOK_URL=https://bot.example.com/webhook
TELEGRAM_WEBHOOK_PATH=/webhook
TELEGRAM_WEBHOOK_SECRET_TOKEN=<random-32-char-secret>
```

### 10.2 Webhook Registration

The bot registers the webhook automatically on startup. To register manually:

```bash
curl -F "url=https://bot.example.com/webhook" \
     -F "secret_token=<TELEGRAM_WEBHOOK_SECRET_TOKEN>" \
     https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook
```

Verify:
```bash
curl https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/getWebhookInfo
```

### 10.3 FSM State Persistence

The bot uses Redis to persist conversation FSM state across restarts. The `REDIS_URL` must match the shared Redis instance.

### 10.4 Bot Commands Reference

| Command | Description |
|---|---|
| `/start` | Welcome message, onboarding |
| `/plan` | Submit a travel brief and begin generation |
| `/refine` | Adjust constraints on an existing plan |

During plan generation the bot sends live progress messages (edits in-place). On completion it sends the full itinerary split across messages, with an optional PDF document attachment.

---

## 11. Production Hardening Checklist

### 11.1 Security

- [ ] All secrets in secrets manager (AWS Secrets Manager / GCP Secret Manager / Vault) — never in code or plain `.env` files committed to git
- [ ] HTTPS / TLS termination on all public endpoints (Ingress + cert-manager + Let's Encrypt)
- [ ] CORS restricted to known frontend origins in FastAPI settings
- [ ] Per-IP and per-user rate limiting (free tier: 5 plans/day; block >50 plans/hour per IP)
- [ ] Input validation: Pydantic strict mode on all request bodies
- [ ] JWT-based authentication with short-lived access tokens and refresh tokens
- [ ] RBAC: user tiers (Free/Pro), B2B API key tiers enforced at route level
- [ ] No PII in structured logs (mask email, phone, name fields)
- [ ] Audit log for all plan creation, delivery, and booking click events
- [ ] Dependency vulnerability scan in CI (`npm audit`, `pip-audit`)
- [ ] SAST scan (Bandit for Python, ESLint security rules for TypeScript) in CI

### 11.2 Performance

- [ ] Redis caching for Destination Research results (7-day TTL per destination slug)
- [ ] LLM model routing: frontier-class only for Orchestrator + Destination + Review; mid-tier for Logistics + Budget
- [ ] Async throughout: all database and HTTP calls use `async/await`; no blocking calls in agent loops
- [ ] SQLAlchemy connection pool: `pool_size=20`, `max_overflow=10`, `pool_timeout=30`
- [ ] CDN for frontend static assets (CloudFront, Fastly, or Cloudflare)
- [ ] Gzip compression on API responses; Brotli for frontend via Nginx
- [ ] Agent deadlines: 45s soft timeout (log warning), 60s hard timeout (abort + error)
- [ ] SSE timeout: set Ingress / ALB idle timeout to 180s minimum

### 11.3 Reliability

- [ ] PostgreSQL automated backups: daily snapshots, 30-day retention, test restore monthly
- [ ] Redis persistence: `--save 60 1` (snapshot every 60s if ≥1 key changed)
- [ ] Readiness probes: `/health` endpoint, checked every 5s, 3-failure threshold before marking unready
- [ ] Liveness probes: checked every 10s, restart container after 3 failures
- [ ] Exponential backoff + jitter on all external API calls (search, maps, hotel, FX, LLM)
- [ ] Circuit breaker: open after 5 consecutive provider failures; half-open after 30s
- [ ] Graceful degradation: if Destination Research fails, serve cached or estimated data with a degraded-mode flag in the response
- [ ] Graceful shutdown: `SIGTERM` handler drains in-flight SSE connections before stopping
- [ ] Disaster recovery targets: RTO ≤4h, RPO ≤1h

### 11.4 Cost Control

- [ ] Hard budget ceiling per request: abort if estimated LLM cost approaches $1.20
- [ ] Semantic caching for popular destinations (saves ~$0.20/hit)
- [ ] Free tier rate limit: 5 plans/day max per user
- [ ] Alert on median cost/plan > $1.00 (Sev 2)
- [ ] Model routing review every sprint: if p50 latency or cost trends up, re-evaluate tier assignment

---

## 12. Monitoring & Alerting

### 12.1 Key Metrics

**Quality (real-time):**

| Metric | Target | Source |
|---|---|---|
| Constraint pass rate | ≥90% | `run_traces.quality_pass` |
| Review false-pass rate | 0 | `run_traces.review_override` |
| Repair loop rate | <10% | `run_traces.repair_count > 0` |
| Degraded output rate | <5% | `run_traces.degraded_flag` |

**Performance:**

| Metric | Target | Source |
|---|---|---|
| p50 end-to-end latency | <60s | `run_traces.duration_ms` |
| p95 end-to-end latency | <120s | `run_traces.duration_ms` |
| Median cost per plan | <$0.80 | `run_traces.cost_usd` |
| Plan completion rate | ≥95% | `run_traces.status = complete` |

**Business:**

| Metric | Target |
|---|---|
| Plan generation → delivered | Track funnel |
| Booking / affiliate CTR | ≥35% |
| 30-day user return rate | ≥25% |

### 12.2 Alerting Thresholds

| Alert | Threshold | Severity | Action |
|---|---|---|---|
| p95 latency | >120s sustained 15m | Sev 2 | Page on-call, check LLM provider |
| Constraint pass rate | <85% over 1h | Sev 1 | Rollback last deploy |
| Review false-pass | Any in 1h | Sev 1 | Immediate investigation, disable generation if needed |
| Cost/plan median | >$1.00 | Sev 2 | Check model routing, disable Live adapters |
| Plan completion | <95% sustained 15m | Sev 2 | Check worker health, restart pods |
| Tool error rate | >20% sustained 15m | Sev 2 | Check provider status, switch to mock |

### 12.3 Distributed Tracing

Every request carries a `trace_id` (UUID, generated at plan creation). Each agent emits a span with:
- `agent_name`, `duration_ms`, `token_count`, `cost_usd`, `tool_calls[]`, `status`

Spans are stored in `run_traces` and can be exported to OpenTelemetry / Jaeger / Datadog.

### 12.4 Dashboards

Recommended dashboard panels:
1. **Quality panel:** Constraint pass rate (rolling 1h/24h), false-pass heatmap
2. **Performance panel:** p50/p95/p99 latency by agent, cost histogram
3. **Funnel panel:** Generate → Stream complete → Delivered → Booking click
4. **Error panel:** Tool error rates by provider, repair loop rates
5. **Cost panel:** Daily LLM spend, cost/plan trend, token breakdown by agent

---

## 13. Pre-Release Gates

Run the following before every production deployment (CI enforces these automatically):

```bash
# 1. Lint (zero violations required)
python -m ruff check backend/app backend/tests telegram_bot evals scripts

# 2. Frontend build (no errors)
cd frontend && npm run build

# 3. Backend tests (100% pass)
cd backend && python -m pytest tests/ -q

# 4. Eval suite (≥90% constraint pass rate)
python -m evals.eval_runner --offline --report
# Check: evals/runs/latest_report.json → constraint_pass_rate ≥ 0.90

# 5. OpenAPI validation
python scripts/validate_openapi.py --write dist/openapi.json

# 6. Benchmark (p50 <60s, cost <$0.80)
python scripts/benchmark_release.py --offline --runs 10 --report
# Check: benchmark_report.json → p50_seconds < 60, median_cost_usd < 0.80
```

**Manual pre-release checklist:**
- [ ] All 6 CI jobs green on the merge commit
- [ ] Container images build successfully
- [ ] Kubernetes manifests apply cleanly to staging
- [ ] Database migrations apply cleanly to staging DB
- [ ] Health endpoints respond on all staging pods
- [ ] Smoke test (one real plan generation) passes on staging
- [ ] Rollback plan documented (previous image SHA noted)
- [ ] On-call engineer notified of upcoming deploy

---

## 14. Troubleshooting

### Plan generation stuck / skeleton screen shows indefinitely

```bash
# Check SSE stream directly
curl -N http://localhost:8000/api/v1/plans/{request_id}/stream
# Should emit events; if silent, SSE connection is broken or backend crashed

# Check backend logs for errors during generation
docker compose logs -f api | Select-String ERROR

# Check Redis is up (agents share state via Redis)
docker compose exec redis redis-cli ping   # → PONG
```

### Review agent passes an over-budget plan (false-pass)

This is a **Sev 1** incident. The Review agent has a validation bug.

```bash
# Run offline evals to reproduce and localize
python -m evals.eval_runner --offline --report
# Look for budget_ok=false + review_pass=true in the report

# Run benchmark to check if it's widespread
python scripts/benchmark_release.py --offline --runs 20 --report
```

Roll back to the last passing deploy while the bug is fixed.

### Telegram messages not delivered

```bash
# Check bot logs
docker compose logs -f telegram_bot

# Verify webhook is registered (prod)
curl https://api.telegram.org/bot<TOKEN>/getWebhookInfo

# In dev (long-polling), check the bot is consuming updates
# Look for "Update received" logs; if silent, bot may be blocked on SSE connection

# Check Redis FSM state
docker compose exec redis redis-cli keys "tg:fsm:*"
```

### p95 latency > 120s

1. Check which agent is slow: `run_traces` table → sort by `duration_ms` → group by `agent_name`
2. Check Groq API status at [status.groq.com](https://status.groq.com)
3. Check Redis cache hit rate (low rate → Destination Research does more LLM calls)
4. Scale API deployment: `kubectl scale deployment api --replicas=3`

### Database connection pool exhausted

```
sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached
```

Increase pool size in `backend/app/config.py`:

```python
SQLALCHEMY_POOL_SIZE = 20
SQLALCHEMY_MAX_OVERFLOW = 10
SQLALCHEMY_POOL_TIMEOUT = 30
```

Then redeploy. If the problem persists, add a PgBouncer sidecar.

### Raw SQL migration fails

Check the API startup logs for the failing SQL statement, then inspect the target table/index in Postgres:

```powershell
docker compose logs -f api | Select-String database
docker compose exec postgres psql -U voyager -d voyager -c "\dt"
docker compose exec postgres psql -U voyager -d voyager -c "\di"
```

Most migrations use `IF NOT EXISTS`, so rerunning them is usually safe. For failed schema changes without a down migration, restore from a DB snapshot or add a corrective SQL migration.

### Frontend cannot reach API (CORS error in browser)

```bash
# Check FRONTEND_BASE_URL in backend/.env matches the actual frontend origin
# e.g., FRONTEND_BASE_URL=http://localhost:5173

# In production, ensure the API's CORS allow_origins includes the frontend domain
# Check FastAPI app startup logs for CORS config output
```

### Docker Compose: "port already in use"

```bash
# Find what's using port 5432 (postgres conflict)
netstat -ano | findstr :5432    # Windows
lsof -i :5432                   # macOS/Linux

# Change the host port in docker-compose.yml
ports:
  - "5433:5432"   # Use 5433 on host instead
```

---

*For architecture decisions and agent design rationale, see [architecture.md](architecture.md). For the full feature roadmap and phase breakdown, see [implementation.md](implementation.md). For the test strategy and eval framework, see [testing.md](testing.md) and [ai_evals.md](ai_evals.md).*
