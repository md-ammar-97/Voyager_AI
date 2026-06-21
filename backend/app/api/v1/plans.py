"""
Plan management endpoints — the primary API surface.
"""

import asyncio
import json
import logging
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.agents.orchestrator import OrchestratorAgent
from app.adapters import LiveToolAdapter, MockToolAdapter
from app.config import get_settings
from app.db import get_db_pool
from app.models.plan_state import (
    Constraints,
    PlanState,
    PlanStatus,
)
from app.redis_client import PlanStateStore, get_redis

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/plans", tags=["plans"])


# ── Request/response schemas ──────────────────────────────────────────────────

class CreatePlanRequest(BaseModel):
    user_brief: str = Field(..., min_length=1, max_length=5000)
    session_token: Optional[str] = None
    locale: Optional[str] = None  # BCP 47 language tag; defaults to 'en'


class ConstraintEditRequest(BaseModel):
    cities: Optional[list[str]] = None
    duration_days: Optional[int] = None
    budget_amount: Optional[float] = None
    budget_currency: Optional[str] = None
    preferences: Optional[list[str]] = None
    avoidances: Optional[list[str]] = None
    travelers: Optional[int] = None


class PlanResponse(BaseModel):
    request_id: str
    status: str
    constraints: Optional[dict] = None
    feasibility: Optional[str] = None
    feasibility_note: Optional[str] = None
    counter_proposals: list[dict] = []
    created_at: str


class RefineRequest(BaseModel):
    nudge: str = Field(..., min_length=1, max_length=1000)
    locale: Optional[str] = None  # Carry forward user's locale preference


class RefineResponse(BaseModel):
    new_request_id: str
    original_request_id: str
    nudge: str
    nudge_summary: str
    affected_agents: list[str]
    affected_days: list[int]
    status: str = "generating"
    version: int


class BookingClickRequest(BaseModel):
    request_id: str
    partner: str
    item_name: str
    item_type: str = ""
    city: str = ""
    booking_url: str = ""


# ── Dependency: shared tool adapter ──────────────────────────────────────────

def get_tools():
    settings = get_settings()
    if settings.environment == "development" and not settings.serper_api_key:
        return MockToolAdapter()
    # Use OTAToolAdapter (wraps Amadeus + live FX) when credentials are configured
    if settings.amadeus_client_id and settings.amadeus_client_secret:
        from app.adapters import OTAToolAdapter
        return OTAToolAdapter()
    return LiveToolAdapter()


async def get_store() -> PlanStateStore:
    r = await get_redis()
    return PlanStateStore(r)


# ── Duplicate submission tracking (in-memory, per process) ───────────────────
_recent_briefs: dict[str, str] = {}  # brief_hash → request_id


def _brief_hash(brief: str, session: Optional[str]) -> str:
    import hashlib
    return hashlib.sha256(f"{brief}::{session}".encode()).hexdigest()[:16]


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("", response_model=PlanResponse)
async def create_plan(
    body: CreatePlanRequest,
    background_tasks: BackgroundTasks,
    store: PlanStateStore = Depends(get_store),
    tools=Depends(get_tools),
):
    """Parse brief, check feasibility, and kick off plan generation."""
    # Idempotency: deduplicate identical briefs within 30s
    h = _brief_hash(body.user_brief, body.session_token)
    if h in _recent_briefs:
        existing_id = _recent_briefs[h]
        if await store.exists(existing_id):
            raw = await store.read(existing_id)
            return PlanResponse(
                request_id=existing_id,
                status=raw.get("status", "pending"),
                constraints=raw.get("constraints"),
                feasibility=raw.get("constraints", {}).get("feasibility") if raw.get("constraints") else None,
                created_at=raw.get("created_at", datetime.utcnow().isoformat()),
            )

    orchestrator = OrchestratorAgent(store)
    constraints, feasibility = await orchestrator.parse_brief(body.user_brief)

    request_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    if feasibility and feasibility.feasibility == "infeasible":
        counter_proposals = await orchestrator.generate_counter_proposals(
            constraints or Constraints(destination="Unknown", duration_days=1, cities=["Unknown"]),
            feasibility,
        )
        # Persist to DB
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO trip_requests (id, user_brief, status, feasibility) VALUES ($1, $2, $3, $4)",
                request_id, body.user_brief, "impossible_brief", "infeasible",
            )
        return PlanResponse(
            request_id=request_id,
            status="impossible_brief",
            feasibility="infeasible",
            feasibility_note=feasibility.feasibility_note,
            counter_proposals=[cp.model_dump() for cp in counter_proposals],
            created_at=now,
        )

    # Detect locale
    from app.i18n.locale import detect_locale
    locale = detect_locale(explicit_locale=body.locale)

    # Create initial plan state
    state = PlanState(
        request_id=request_id,
        status=PlanStatus.confirmed,
        constraints=constraints,
        locale=locale,
        created_at=now,
        updated_at=now,
    )
    await store.create(state.model_dump(mode="json"))

    # Persist to DB
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO trip_requests (id, user_brief, status, destination, duration_days, cities, feasibility)
               VALUES ($1, $2, $3, $4, $5, $6, $7)""",
            request_id,
            body.user_brief,
            "confirmed",
            constraints.destination if constraints else None,
            constraints.duration_days if constraints else None,
            constraints.cities if constraints else [],
            feasibility.feasibility if feasibility else "feasible",
        )

    # Track for dedup
    _recent_briefs[h] = request_id

    # Start pipeline in background
    background_tasks.add_task(
        orchestrator.run_full_pipeline,
        request_id=request_id,
        constraints=constraints,
        tools=tools,
        plan_state=state,
    )

    return PlanResponse(
        request_id=request_id,
        status="confirmed",
        constraints=constraints.model_dump(mode="json") if constraints else None,
        feasibility=feasibility.feasibility if feasibility else "feasible",
        feasibility_note=feasibility.feasibility_note if feasibility else None,
        created_at=now,
    )


@router.get("/{request_id}")
async def get_plan(
    request_id: str,
    store: PlanStateStore = Depends(get_store),
):
    """Polling fallback — returns the current plan state."""
    raw = await store.read(request_id)
    if raw:
        return raw

    # Try Postgres for completed plans
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT plan_state FROM itineraries WHERE request_id=$1 ORDER BY created_at DESC LIMIT 1",
            request_id,
        )
    if row:
        return json.loads(row["plan_state"])

    raise HTTPException(status_code=404, detail=f"Plan {request_id} not found")


@router.get("/{request_id}/stream")
async def stream_plan(request_id: str, store: PlanStateStore = Depends(get_store)):
    """
    SSE endpoint. Subscribes to Redis pub/sub for the request_id channel
    and forwards events to the client.
    A heartbeat comment is sent every 15 s so the browser never times out
    during long LLM calls (which can take 30-60 s with a fallback provider).
    """
    _HEARTBEAT_INTERVAL = 15.0

    async def event_generator():
        r = await get_redis()
        pubsub = r.pubsub()
        channel = f"plan:{request_id}:updates"
        await pubsub.subscribe(channel)

        # Send current state as first event, enriched with per-agent Redis statuses
        # so a late-connecting client can hydrate the Agent Activity panel even if
        # agent_update events fired before the EventSource connected.
        raw = await store.read(request_id)
        if raw:
            _AGENT_NAMES = ["Orchestrator", "Destination Research", "Logistics", "Budget", "Review"]
            agent_statuses: dict = {}
            for _name in _AGENT_NAMES:
                _s = await store.get_agent_status(request_id, _name)
                if _s:
                    agent_statuses[_name] = _s
            snapshot_data = {**raw, "agent_statuses": agent_statuses}
            yield f"data: {json.dumps({'event': 'state_snapshot', 'data': snapshot_data})}\n\n"
            # Plan already in a terminal state — close immediately; no heartbeat loop needed.
            _TERMINAL = {"complete", "complete_with_gap", "degraded", "error", "impossible_brief"}
            if raw.get("status") in _TERMINAL:
                return

        # Background task pumps Redis messages into a queue so we can apply
        # a timeout and inject heartbeats without blocking the listen() iterator.
        queue: asyncio.Queue = asyncio.Queue()

        async def _pump():
            max_retries = 3
            attempt = 0
            while attempt <= max_retries:
                try:
                    async for message in pubsub.listen():
                        if message["type"] == "message":
                            await queue.put(message["data"])
                            try:
                                if json.loads(message["data"]).get("event") in ("plan_complete", "error"):
                                    return
                            except Exception:
                                pass
                    return  # pubsub.listen() ended cleanly
                except asyncio.CancelledError:
                    return
                except Exception as exc:
                    attempt += 1
                    logger.warning(
                        "SSE pump error for %s (attempt %d/%d): %s",
                        request_id, attempt, max_retries, exc,
                    )
                    if attempt > max_retries:
                        break
                    await asyncio.sleep(float(attempt))  # 1 s, 2 s, 3 s back-off
                    try:
                        await pubsub.subscribe(channel)
                    except Exception as sub_exc:
                        logger.error("Pump re-subscribe failed for %s: %s", request_id, sub_exc)
            await queue.put(None)  # sentinel — all retries exhausted

        pump_task = asyncio.create_task(_pump())

        try:
            while True:
                try:
                    data = await asyncio.wait_for(queue.get(), timeout=_HEARTBEAT_INTERVAL)
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    continue

                if data is None:
                    break  # pump ended (plan_complete / error / disconnect)

                yield f"data: {data}\n\n"
                try:
                    if json.loads(data).get("event") in ("plan_complete", "error"):
                        break
                except Exception:
                    pass
        except asyncio.CancelledError:
            pass
        finally:
            pump_task.cancel()
            await pubsub.unsubscribe(channel)
            await pubsub.close()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.patch("/{request_id}/constraints")
async def update_constraints(
    request_id: str,
    body: ConstraintEditRequest,
    store: PlanStateStore = Depends(get_store),
):
    """Let the user edit chips before confirming generation."""
    raw = await store.read(request_id)
    if not raw:
        raise HTTPException(status_code=404, detail="Plan not found")

    state = PlanState(**raw)
    if not state.constraints:
        raise HTTPException(status_code=400, detail="No constraints to update")

    updates = body.model_dump(exclude_none=True)
    constraints_dict = state.constraints.model_dump(mode="json")
    constraints_dict.update(updates)

    # Re-validate
    try:
        updated = Constraints(**constraints_dict)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    await store.write_namespace(request_id, "constraints", updated.model_dump(mode="json"))
    return {"request_id": request_id, "constraints": updated.model_dump(mode="json")}


@router.patch("/{request_id}/refine", response_model=RefineResponse)
async def refine_plan(
    request_id: str,
    body: RefineRequest,
    background_tasks: BackgroundTasks,
    store: PlanStateStore = Depends(get_store),
    tools=Depends(get_tools),
):
    """
    Targeted refinement: classifies the nudge, re-dispatches only affected agents,
    re-synthesizes, and returns a new request_id for the new version.
    """
    from app.agents.nudge_classifier import classify_nudge
    from app.models.plan_state import RepairAction

    raw = await store.read(request_id)
    if not raw:
        # Try Postgres for completed plans that fell out of Redis TTL
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT plan_state FROM itineraries WHERE request_id=$1 ORDER BY created_at DESC LIMIT 1",
                request_id,
            )
        if not row:
            raise HTTPException(status_code=404, detail="Plan not found")
        raw = json.loads(row["plan_state"])

    state = PlanState(**raw)
    if state.status not in (PlanStatus.complete,):
        raise HTTPException(
            status_code=409,
            detail=f"Plan must be complete before refining (current status: {state.status.value})",
        )
    if not state.constraints:
        raise HTTPException(status_code=422, detail="Plan has no constraints — cannot refine")

    # Step 1: Classify the nudge
    intent = await classify_nudge(
        nudge=body.nudge,
        constraints=state.constraints,
        current_version=state.version,
    )

    # Step 2: Create new plan state (new version, carries forward current itinerary as base)
    new_request_id = str(uuid.uuid4())
    new_version = state.version + 1
    constraints = state.constraints
    if body.locale:
        constraints = constraints.model_copy(update={"locale": body.locale})

    new_state = PlanState(
        request_id=new_request_id,
        version=new_version,
        constraints=constraints,
        status=PlanStatus.confirmed,
        # Carry forward the previous itinerary so partial re-dispatch can reference it
        final_itinerary=state.final_itinerary,
        recommendations=state.recommendations,
        stay_plan=state.stay_plan,
        transport_plan=state.transport_plan,
        day_skeleton=state.day_skeleton,
        budget_breakdown=state.budget_breakdown,
        created_at=datetime.utcnow().isoformat(),
        updated_at=datetime.utcnow().isoformat(),
    )
    await store.create(new_state.model_dump(mode="json"))

    # Persist lineage to DB
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO trip_requests (id, user_brief, status, destination, duration_days, cities, feasibility)
               VALUES ($1, $2, $3, $4, $5, $6, $7)""",
            new_request_id,
            body.nudge,
            "confirmed",
            constraints.destination,
            constraints.duration_days,
            constraints.cities,
            "feasible",
        )

    # Step 3: Build repair actions from intent
    repair_actions = [
        RepairAction(
            target_agent=agent,
            instruction=intent.repair_instructions.get(agent, body.nudge),
            priority="critical",
        )
        for agent in intent.affected_agents
    ]

    # Step 4: Kick off targeted pipeline in background
    orchestrator = OrchestratorAgent(store)
    background_tasks.add_task(
        orchestrator.run_full_pipeline,
        request_id=new_request_id,
        constraints=constraints,
        tools=tools,
        plan_state=new_state,
        repair_actions=repair_actions,
    )

    return RefineResponse(
        new_request_id=new_request_id,
        original_request_id=request_id,
        nudge=body.nudge,
        nudge_summary=intent.summary,
        affected_agents=intent.affected_agents,
        affected_days=intent.affected_days,
        status="generating",
        version=new_version,
    )


@router.get("/{request_id}/versions")
async def get_versions(request_id: str):
    """Return all versions of a plan (refinements)."""
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, version, created_at, review_pass, final_status FROM itineraries WHERE request_id=$1 ORDER BY version",
            request_id,
        )
    return [dict(r) for r in rows]


# ── Delivery endpoints ────────────────────────────────────────────────────────

class DeliveryRequest(BaseModel):
    email: Optional[EmailStr] = None
    telegram_chat_id: Optional[str] = None

    @field_validator("email", "telegram_chat_id", mode="before")
    @classmethod
    def _strip_empty(cls, v):
        return v or None

    def model_post_init(self, __context) -> None:
        if not self.email and not self.telegram_chat_id:
            raise ValueError("Provide at least one of: email, telegram_chat_id")


class DeliveryResponse(BaseModel):
    delivery_id: str
    queued_for: list[str]
    status: str = "queued"
    estimated_delivery_seconds: int = 30


class DeliveryStatusResponse(BaseModel):
    delivery_id: str
    status: str
    channels_requested: list[str]
    channels_delivered: list[str]
    queued_at: Optional[str]
    delivered_at: Optional[str]
    last_error: Optional[str]
    attempts: int


def _get_delivery_service():
    from app.delivery.service import DeliveryService
    return DeliveryService()


@router.post("/{request_id}/delivery", response_model=DeliveryResponse)
async def request_delivery(
    request_id: str,
    body: DeliveryRequest,
):
    """Queue email and/or Telegram delivery for a completed plan."""
    from app.delivery.service import DeliveryService
    from app.delivery.exceptions import DeliveryError
    svc = DeliveryService()
    try:
        delivery_id = await svc.queue_delivery(
            request_id=request_id,
            email=str(body.email) if body.email else None,
            telegram_chat_id=body.telegram_chat_id,
        )
    except DeliveryError as exc:
        msg = str(exc)
        if "not found" in msg:
            raise HTTPException(status_code=404, detail=msg)
        if "not complete" in msg:
            raise HTTPException(status_code=409, detail=msg)
        if "Rate limit" in msg:
            raise HTTPException(status_code=429, detail=msg)
        raise HTTPException(status_code=400, detail=msg)

    queued_for: list[str] = []
    if body.email:
        queued_for.append("email")
    if body.telegram_chat_id:
        queued_for.append("telegram")

    return DeliveryResponse(
        delivery_id=delivery_id,
        queued_for=queued_for,
    )


@router.get("/{request_id}/delivery/{delivery_id}", response_model=DeliveryStatusResponse)
async def get_delivery_status(request_id: str, delivery_id: str):
    """Poll delivery job status."""
    from app.delivery.service import DeliveryService
    from app.delivery.exceptions import DeliveryError
    svc = DeliveryService()
    try:
        row = await svc.get_delivery_status(delivery_id)
    except DeliveryError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    def _ts(v) -> Optional[str]:
        return v.isoformat() if v else None

    return DeliveryStatusResponse(
        delivery_id=str(row["id"]),
        status=row["status"],
        channels_requested=list(row["channels_requested"] or []),
        channels_delivered=list(row["channels_delivered"] or []),
        queued_at=_ts(row.get("queued_at")),
        delivered_at=_ts(row.get("delivered_at")),
        last_error=row.get("last_error"),
        attempts=row.get("attempts", 0),
    )


# ── GeoJSON map endpoint (Epic 2 / BATCH D1) ─────────────────────────────────

@router.get("/{request_id}/map")
async def get_plan_map(
    request_id: str,
    store: PlanStateStore = Depends(get_store),
):
    """
    Return a GeoJSON FeatureCollection for the plan:
    - Point features for each recommendation with lat/lng
    - LineString features for each inter-city transport leg
    - Point features for each stay segment (hotel area centroid)
    """
    raw = await store.read(request_id)
    if not raw:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT plan_state FROM itineraries WHERE request_id=$1 ORDER BY created_at DESC LIMIT 1",
                request_id,
            )
        if not row:
            raise HTTPException(status_code=404, detail=f"Plan {request_id} not found")
        raw = json.loads(row["plan_state"])

    state = PlanState(**raw)
    features: list[dict] = []

    # Recommendation points
    for rec in state.recommendations:
        if rec.lat is None or rec.lng is None:
            continue
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [rec.lng, rec.lat]},
            "properties": {
                "feature_type": "recommendation",
                "id": rec.id,
                "name": rec.name,
                "city": rec.city,
                "type": rec.type.value,
                "crowd_level": rec.crowd_level,
                "priority": rec.priority,
                "est_cost": rec.est_cost,
            },
        })

    # Stay segment points (hotel area centroids)
    for stay in state.stay_plan:
        if stay.lat is None or stay.lng is None:
            continue
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [stay.lng, stay.lat]},
            "properties": {
                "feature_type": "stay",
                "city": stay.city,
                "area": stay.area,
                "nights": stay.nights,
                "est_cost_per_night": stay.est_cost_per_night,
                "check_in_day": stay.check_in_day,
                "check_out_day": stay.check_out_day,
            },
        })

    # Transit LineStrings — build city→coordinates map from recommendations + stays
    city_coords: dict[str, list[float]] = {}
    for rec in state.recommendations:
        if rec.lat is not None and rec.lng is not None:
            city_coords.setdefault(rec.city.lower(), [rec.lng, rec.lat])
    for stay in state.stay_plan:
        if stay.lat is not None and stay.lng is not None:
            city_coords.setdefault(stay.city.lower(), [stay.lng, stay.lat])

    for seg in state.transport_plan:
        a = city_coords.get(seg.from_.lower())
        b = city_coords.get(seg.to.lower())
        if not (a and b):
            continue
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [a, b]},
            "properties": {
                "feature_type": "transit",
                "from": seg.from_,
                "to": seg.to,
                "mode": seg.mode.value if hasattr(seg.mode, "value") else seg.mode,
                "duration_min": seg.duration_min,
                "est_cost": seg.est_cost,
                "day": seg.day,
            },
        })

    return {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {
            "request_id": request_id,
            "total_features": len(features),
            "recommendation_count": sum(1 for f in features if f["properties"]["feature_type"] == "recommendation"),
            "stay_count": sum(1 for f in features if f["properties"]["feature_type"] == "stay"),
            "transit_count": sum(1 for f in features if f["properties"]["feature_type"] == "transit"),
        },
    }


# ── Translation endpoint (Epic R17) ──────────────────────────────────────────

@router.get("/{request_id}/translated")
async def get_translated_plan(
    request_id: str,
    locale: str = "en",
    store: PlanStateStore = Depends(get_store),
):
    """
    Return the plan itinerary translated into `locale`.
    Falls back to cached translation in DB, then runs LLM translation on demand.
    English locale returns the original without any translation.
    """
    from app.i18n.locale import (
        SUPPORTED_LOCALES,
        get_cached_translation,
        translate_itinerary,
        cache_translation,
    )
    from app.agents.llm_client import llm_json_call

    locale = locale.lower().split("-")[0]
    if locale not in SUPPORTED_LOCALES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported locale '{locale}'. Supported: {sorted(SUPPORTED_LOCALES)}",
        )

    # Resolve the itinerary
    raw = await store.read(request_id)
    if not raw:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT plan_state, id as itinerary_db_id FROM itineraries WHERE request_id=$1 ORDER BY created_at DESC LIMIT 1",
                request_id,
            )
        if not row:
            raise HTTPException(status_code=404, detail=f"Plan {request_id} not found")
        raw = json.loads(row["plan_state"])
        itinerary_db_id = str(row["itinerary_db_id"])
    else:
        itinerary_db_id = None  # Not yet persisted; skip DB translation cache

    state = PlanState(**raw)
    if state.status not in (PlanStatus.complete,):
        raise HTTPException(status_code=409, detail="Plan must be complete to request a translation")

    itinerary_dict = (
        state.final_itinerary.model_dump(mode="json") if state.final_itinerary else
        raw.get("final_itinerary") or {}
    )

    if locale == "en":
        return {"request_id": request_id, "locale": "en", "itinerary": itinerary_dict, "source": "original"}

    # Check DB cache
    if itinerary_db_id:
        cached = await get_cached_translation(itinerary_db_id, locale)
        if cached:
            return {"request_id": request_id, "locale": locale, "itinerary": cached, "source": "cache"}

    # On-demand LLM translation
    async def _llm_call(system: str, user: str, model_tier: str = "fast",
                        temperature: float = 0.1, max_tokens: int = 2000) -> str:
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        raw_resp, _ = await llm_json_call(msgs, temperature=temperature, max_tokens=max_tokens)
        if isinstance(raw_resp, str):
            return raw_resp
        return json.dumps(raw_resp)

    translated = await translate_itinerary(itinerary_dict, locale, _llm_call)

    # Persist to DB cache if we have an itinerary_db_id
    if itinerary_db_id:
        await cache_translation(itinerary_db_id, locale, translated)

    return {"request_id": request_id, "locale": locale, "itinerary": translated, "source": "translated"}


# ── Share link endpoints (BATCH F1) ──────────────────────────────────────────

class ShareResponse(BaseModel):
    share_token: str
    share_url: str
    expires_at: str


@router.post("/{request_id}/share", response_model=ShareResponse)
async def create_share_link(
    request_id: str,
    store: PlanStateStore = Depends(get_store),
):
    """
    Generate a public share token for a completed plan.
    If a token already exists and hasn't expired, returns the same token.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """SELECT id, share_token, share_expires_at
               FROM itineraries WHERE request_id=$1 ORDER BY created_at DESC LIMIT 1""",
            request_id,
        )
    if not row:
        # Fall back to Redis for in-progress plans
        raw = await store.read(request_id)
        if not raw:
            raise HTTPException(status_code=404, detail=f"Plan {request_id} not found")
        state = PlanState(**raw)
        if state.status not in (PlanStatus.complete,):
            raise HTTPException(
                status_code=409,
                detail=f"Plan must be complete before sharing (current status: {state.status.value})",
            )
        raise HTTPException(
            status_code=409,
            detail="Plan is not yet persisted. Please wait for generation to finish.",
        )

    itinerary_id = row["id"]
    existing_token = row["share_token"]
    existing_expiry = row["share_expires_at"]
    now = datetime.utcnow()

    # Reuse existing non-expired token
    if existing_token and existing_expiry and existing_expiry.replace(tzinfo=None) > now:
        settings = get_settings()
        share_url = f"{settings.frontend_base_url}/share/{existing_token}"
        return ShareResponse(
            share_token=existing_token,
            share_url=share_url,
            expires_at=existing_expiry.isoformat(),
        )

    # Generate a new token
    token = secrets.token_urlsafe(24)
    expires_at = now + timedelta(days=30)

    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE itineraries SET share_token=$1, share_expires_at=$2 WHERE id=$3",
            token,
            expires_at,
            itinerary_id,
        )

    settings = get_settings()
    share_url = f"{settings.frontend_base_url}/share/{token}"
    return ShareResponse(
        share_token=token,
        share_url=share_url,
        expires_at=expires_at.isoformat(),
    )


@router.get("/{request_id}/pdf")
async def export_plan_pdf(
    request_id: str,
    store: PlanStateStore = Depends(get_store),
):
    """
    Generate and return a PDF of the completed plan.
    Uses WeasyPrint via thread pool; falls back to text-only PDF on OOM.
    """
    from app.delivery.pdf_renderer import render_pdf

    raw = await store.read(request_id)
    if not raw:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT plan_state FROM itineraries WHERE request_id=$1 ORDER BY created_at DESC LIMIT 1",
                request_id,
            )
        if not row:
            raise HTTPException(status_code=404, detail=f"Plan {request_id} not found")
        raw = json.loads(row["plan_state"])

    state = PlanState(**raw)
    if state.status not in (PlanStatus.complete,):
        raise HTTPException(status_code=409, detail="Plan must be complete to export PDF")

    itinerary_dict = (
        state.final_itinerary.model_dump(mode="json")
        if state.final_itinerary
        else raw.get("final_itinerary") or {}
    )
    review_pass = state.review_verdict.pass_ if state.review_verdict else False
    score = state.review_verdict.score if state.review_verdict else 0.0

    pdf_bytes = await render_pdf(itinerary_dict, review_pass=review_pass, score=score)

    dest = itinerary_dict.get("trip_summary", {}).get("destination", "itinerary")
    filename = f"voyager-{dest.lower().replace(' ', '-')[:30]}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/share/{token}")
async def get_shared_plan(token: str):
    """
    Public read-only endpoint — resolves a share token to a plan.
    Returns the itinerary without any auth requirement.
    Validates token expiry.
    """
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """SELECT plan_state, share_expires_at, destination, cities, duration_days,
                      estimated_total, currency, review_pass, review_score
               FROM itineraries
               WHERE share_token=$1
               LIMIT 1""",
            token,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Share link not found or has expired")

    expiry = row["share_expires_at"]
    if expiry and expiry.replace(tzinfo=None) < datetime.utcnow():
        raise HTTPException(status_code=410, detail="Share link has expired")

    return {
        "share_token": token,
        "read_only": True,
        "plan": json.loads(row["plan_state"]),
        "summary": {
            "destination": row["destination"],
            "cities": list(row["cities"] or []),
            "duration_days": row["duration_days"],
            "estimated_total": float(row["estimated_total"] or 0),
            "currency": row["currency"],
            "review_pass": row["review_pass"],
            "review_score": float(row["review_score"] or 0),
        },
    }
