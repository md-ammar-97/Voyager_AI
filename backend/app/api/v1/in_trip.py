"""
In-Trip Companion API — Epic R19.

Endpoints for activating a trip (switching from planning → active mode),
marking days complete, triggering re-plans for disruptions, and serving
a mobile-optimized view of the current day.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/plans", tags=["in_trip"])


def _json_object(value: Any) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return {}


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class ActivateTripRequest(BaseModel):
    started_at: Optional[str] = None  # ISO datetime; defaults to now()


class ActivateTripResponse(BaseModel):
    request_id: str
    trip_mode: str  # "active"
    trip_started_at: str
    current_day: int


class DayCompleteRequest(BaseModel):
    notes: Optional[str] = None  # user note about the day


class DayCompleteResponse(BaseModel):
    request_id: str
    day_number: int
    completed_at: str
    completed_days: list[int]


class ReplanRequest(BaseModel):
    trigger_reason: str  # e.g. "weather", "missed_transport", "budget_shortfall"
    affected_days: Optional[list[int]] = None
    notes: Optional[str] = None


class ReplanResponse(BaseModel):
    request_id: str
    replan_event_id: str
    trigger_reason: str
    status: str  # "pending"
    estimated_completion_seconds: int


class MobileViewResponse(BaseModel):
    request_id: str
    destination: str
    trip_mode: str
    current_day: int
    today: Optional[dict]
    completed_days: list[int]
    days_remaining: int


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/{request_id}/activate", response_model=ActivateTripResponse, status_code=200)
async def activate_trip(request_id: str, body: ActivateTripRequest):
    """
    Switch a completed plan from planning mode to active/in-trip mode.
    Records trip_started_at and sets current_day = 1.
    """
    try:
        _validate_uuid(request_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid request_id format")

    started_at = body.started_at or datetime.now(timezone.utc).isoformat()

    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT id, status, trip_mode FROM trip_requests WHERE id=$1",
                uuid.UUID(request_id),
            )
            if not row:
                raise HTTPException(status_code=404, detail="Plan not found")
            if row["status"] != "complete":
                raise HTTPException(
                    status_code=409,
                    detail=f"Plan must be complete to activate in-trip mode (current status: {row['status']})",
                )
            await conn.execute(
                """
                UPDATE trip_requests
                SET trip_mode='active', trip_started_at=$2, current_day=1, updated_at=now()
                WHERE id=$1
                """,
                uuid.UUID(request_id),
                datetime.fromisoformat(started_at.replace("Z", "+00:00")),
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("activate_trip failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to activate trip")

    return ActivateTripResponse(
        request_id=request_id,
        trip_mode="active",
        trip_started_at=started_at,
        current_day=1,
    )


@router.post("/{request_id}/days/{day_number}/complete", response_model=DayCompleteResponse, status_code=200)
async def complete_day(request_id: str, day_number: int, body: DayCompleteRequest):
    """
    Mark a specific day as complete and advance current_day to day_number + 1.
    Idempotent: re-completing an already-complete day returns 200.
    """
    try:
        _validate_uuid(request_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid request_id format")

    if day_number < 1:
        raise HTTPException(status_code=400, detail="day_number must be >= 1")

    completed_days: list[int] = []

    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT trip_mode, current_day FROM trip_requests WHERE id=$1",
                uuid.UUID(request_id),
            )
            if not row:
                raise HTTPException(status_code=404, detail="Plan not found")
            if row["trip_mode"] != "active":
                raise HTTPException(
                    status_code=409,
                    detail="Trip must be in active mode to mark day complete",
                )

            # Upsert day_completions
            await conn.execute(
                """
                INSERT INTO day_completions (request_id, day_number, notes, completed_at)
                VALUES ($1, $2, $3, now())
                ON CONFLICT (request_id, day_number) DO NOTHING
                """,
                uuid.UUID(request_id),
                day_number,
                body.notes,
            )

            # Advance current_day
            next_day = day_number + 1
            await conn.execute(
                """
                UPDATE trip_requests
                SET current_day=GREATEST(current_day, $2), updated_at=now()
                WHERE id=$1
                """,
                uuid.UUID(request_id),
                next_day,
            )

            rows = await conn.fetch(
                "SELECT day_number FROM day_completions WHERE request_id=$1 ORDER BY day_number",
                uuid.UUID(request_id),
            )
            completed_days = [r["day_number"] for r in rows]

    except HTTPException:
        raise
    except Exception as exc:
        logger.error("complete_day failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to mark day complete")

    return DayCompleteResponse(
        request_id=request_id,
        day_number=day_number,
        completed_at=datetime.now(timezone.utc).isoformat(),
        completed_days=completed_days,
    )


@router.post("/{request_id}/replan", response_model=ReplanResponse, status_code=202)
async def trigger_replan(request_id: str, body: ReplanRequest):
    """
    Trigger a re-planning event for remaining days.
    Queues a replan_events row; the orchestrator picks it up on its next tick.
    """
    try:
        _validate_uuid(request_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid request_id format")

    replan_id = str(uuid.uuid4())

    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT trip_mode, current_day FROM trip_requests WHERE id=$1",
                uuid.UUID(request_id),
            )
            if not row:
                raise HTTPException(status_code=404, detail="Plan not found")
            if row["trip_mode"] != "active":
                raise HTTPException(
                    status_code=409,
                    detail="Replan is only available during active trips",
                )

            # Check for an already-pending replan
            pending = await conn.fetchval(
                "SELECT id FROM replan_events WHERE original_request_id=$1 AND status='pending'",
                uuid.UUID(request_id),
            )
            if pending:
                raise HTTPException(
                    status_code=409,
                    detail="A replan is already in progress. Please wait for it to complete.",
                )

            affected_days = body.affected_days or [row["current_day"] or 1]
            day_number = affected_days[0]
            trigger_note = body.notes
            if len(affected_days) > 1:
                prefix = f"Affected days: {', '.join(str(day) for day in affected_days)}"
                trigger_note = f"{prefix}. {body.notes or ''}".strip()

            await conn.execute(
                """
                INSERT INTO replan_events
                  (id, original_request_id, day_number, trigger_reason, trigger_note, status)
                VALUES ($1, $2, $3, $4, $5, 'pending')
                """,
                uuid.UUID(replan_id),
                uuid.UUID(request_id),
                day_number,
                body.trigger_reason,
                trigger_note,
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("trigger_replan failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to queue replan")

    return ReplanResponse(
        request_id=request_id,
        replan_event_id=replan_id,
        trigger_reason=body.trigger_reason,
        status="pending",
        estimated_completion_seconds=45,
    )


@router.get("/{request_id}/mobile", response_model=MobileViewResponse)
async def get_mobile_view(request_id: str):
    """
    Mobile-optimized summary of the current trip state.
    Returns today's schedule, completed days, and trip metadata.
    """
    try:
        _validate_uuid(request_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid request_id format")

    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, destination, trip_mode, current_day
                FROM trip_requests
                WHERE id=$1
                """,
                uuid.UUID(request_id),
            )
            if not row:
                raise HTTPException(status_code=404, detail="Plan not found")

            plan_row = await conn.fetchrow(
                """
                SELECT plan_state
                FROM itineraries
                WHERE request_id=$1
                ORDER BY created_at DESC
                LIMIT 1
                """,
                uuid.UUID(request_id),
            )

            completed_rows = await conn.fetch(
                "SELECT day_number FROM day_completions WHERE request_id=$1 ORDER BY day_number",
                uuid.UUID(request_id),
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("get_mobile_view failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to fetch mobile view")

    current_day = row["current_day"] or 1
    completed_days = [r["day_number"] for r in completed_rows]
    final_state = _json_object(plan_row["plan_state"]) if plan_row else {}

    itinerary = final_state.get("final_itinerary") or final_state.get("itinerary") or {}
    days = itinerary.get("days", [])
    today_data = None
    total_days = len(days)

    if days and 1 <= current_day <= len(days):
        d = days[current_day - 1]
        today_data = {
            "day_number": current_day,
            "date": d.get("date"),
            "city": d.get("city", ""),
            "theme": d.get("theme"),
            "blocks": [
                {
                    "time": b.get("time"),
                    "slot": b.get("slot"),
                    "title": b.get("title"),
                    "crowd_level": b.get("crowd_level"),
                    "est_cost": b.get("est_cost"),
                }
                for b in d.get("blocks", [])[:6]  # max 6 items for mobile
            ],
        }

    days_remaining = max(0, total_days - len(completed_days))

    return MobileViewResponse(
        request_id=request_id,
        destination=row["destination"] or "",
        trip_mode=row["trip_mode"] or "planning",
        current_day=current_day,
        today=today_data,
        completed_days=completed_days,
        days_remaining=days_remaining,
    )


@router.get("/{request_id}/weather")
async def get_trip_weather(
    request_id: str,
    city: str = Query(..., min_length=1, description="City name to fetch weather for"),
    days: int = Query(5, ge=1, le=14),
):
    """
    Fetch a weather forecast for the given city using Open-Meteo (free, no API key).
    Typically called with the current day's city from the mobile view.
    """
    try:
        _validate_uuid(request_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid request_id format")

    from app.adapters.weather import WeatherAdapter
    forecast = await WeatherAdapter().get_forecast(city.strip(), days=days)
    if not forecast:
        raise HTTPException(status_code=503, detail=f"Weather data unavailable for '{city}'")
    return forecast.model_dump()


@router.get("/{request_id}/flight-status")
async def get_flight_status(
    request_id: str,
    flight: str = Query(..., min_length=3, max_length=10, description="IATA flight number, e.g. JL123"),
):
    """
    Real-time flight status for a flight number.
    Uses FlightAware AeroAPI (primary) and OpenSky Network (fallback).
    Both credentials are optional — returns status=Unknown when neither is configured.
    """
    try:
        _validate_uuid(request_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid request_id format")

    from app.config import get_settings
    from app.adapters.flight_status import FlightStatusAdapter

    s = get_settings()
    adapter = FlightStatusAdapter(
        fa_key=s.flightaware_api_key,
        os_id=s.opensky_client_id,
        os_secret=s.opensky_client_secret,
    )
    status = await adapter.get_status(flight.strip())
    return status.model_dump()


def _validate_uuid(value: str) -> None:
    uuid.UUID(value)
