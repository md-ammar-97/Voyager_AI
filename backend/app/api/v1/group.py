"""
Group / Collaborative Planning endpoints — Epic R16.

POST /api/v1/plans/{request_id}/collaborators      — invite a collaborator
DELETE /api/v1/plans/{request_id}/collaborators/{id} — remove collaborator
GET  /api/v1/plans/{request_id}/collaborators       — list collaborators
POST /api/v1/plans/{request_id}/cost-split          — compute per-person split
POST /api/v1/plans/{request_id}/proposals           — propose a constraint change
PATCH /api/v1/plans/{request_id}/proposals/{id}     — accept / reject proposal
GET  /api/v1/invites/{token}                        — resolve invite token
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.config import get_settings
from app.db import get_db_pool
from app.redis_client import PlanStateStore, get_redis

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/plans", tags=["group"])


# ── Schemas ────────────────────────────────────────────────────────────────────

class InviteRequest(BaseModel):
    display_name: str
    role: Literal["editor", "viewer"] = "viewer"
    email: Optional[str] = None


class InviteResponse(BaseModel):
    collaborator_id: str
    invite_token: str
    invite_url: str
    expires_at: str


class CostSplitResponse(BaseModel):
    total_estimated: float
    currency: str
    travelers: int
    per_person: float
    breakdown: dict[str, float]  # category → per-person amount


class ProposalRequest(BaseModel):
    field: Literal["cities", "budget_amount", "duration_days", "preferences", "avoidances"]
    new_value: object
    proposed_by_name: str


class ProposalReviewRequest(BaseModel):
    action: Literal["accept", "reject"]
    reviewer_name: Optional[str] = None


# ── Endpoints ──────────────────────────────────────────────────────────────────

def _json_value(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _plan_dict(value: Any) -> dict:
    parsed = _json_value(value)
    return parsed if isinstance(parsed, dict) else {}


def _json_ready(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    if isinstance(value, dict):
        return {key: _json_ready(item) for key, item in value.items()}
    return value


def _constraint_value(plan: dict, trip_row: Any, field: str) -> Any:
    constraints = plan.get("constraints") or {}
    if field == "budget_amount":
        budget = constraints.get("budget") if isinstance(constraints, dict) else None
        if isinstance(budget, dict) and budget.get("amount") is not None:
            return _json_ready(budget.get("amount"))
        return _json_ready(trip_row["budget_amount"])
    if isinstance(constraints, dict) and field in constraints:
        return _json_ready(constraints[field])
    return _json_ready(trip_row[field])


async def _update_trip_constraint(conn, request_id: str, field: str, value: Any) -> None:
    trip_id = uuid.UUID(request_id)
    if field == "budget_amount":
        await conn.execute(
            "UPDATE trip_requests SET budget_amount=$1, updated_at=now() WHERE id=$2",
            value,
            trip_id,
        )
    elif field == "cities":
        await conn.execute(
            "UPDATE trip_requests SET cities=$1, updated_at=now() WHERE id=$2",
            value,
            trip_id,
        )
    elif field == "duration_days":
        await conn.execute(
            "UPDATE trip_requests SET duration_days=$1, updated_at=now() WHERE id=$2",
            value,
            trip_id,
        )
    elif field == "preferences":
        await conn.execute(
            "UPDATE trip_requests SET preferences=$1, updated_at=now() WHERE id=$2",
            value,
            trip_id,
        )
    elif field == "avoidances":
        await conn.execute(
            "UPDATE trip_requests SET avoidances=$1, updated_at=now() WHERE id=$2",
            value,
            trip_id,
        )


@router.post("/{request_id}/collaborators", response_model=InviteResponse)
async def invite_collaborator(request_id: str, body: InviteRequest):
    pool = await get_db_pool()
    token = secrets.token_urlsafe(32)
    expires = datetime.now(tz=timezone.utc) + timedelta(days=7)
    collab_id = str(uuid.uuid4())

    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT id FROM trip_requests WHERE id=$1", uuid.UUID(request_id))
        if not row:
            raise HTTPException(status_code=404, detail="Plan not found")

        await conn.execute(
            """
            INSERT INTO plan_collaborators
              (id, request_id, display_name, role, invite_token, invite_expires_at)
            VALUES ($1, $2, $3, $4, $5, $6)
            """,
            uuid.UUID(collab_id),
            uuid.UUID(request_id),
            body.display_name,
            body.role,
            token,
            expires,
        )

    settings = get_settings()
    base_url = settings.frontend_base_url.rstrip("/")
    invite_url = f"{base_url}/invite/{token}"

    if body.email:
        asyncio.create_task(_send_invite_email(body.email, body.display_name, invite_url))

    return InviteResponse(
        collaborator_id=collab_id,
        invite_token=token,
        invite_url=invite_url,
        expires_at=expires.isoformat(),
    )


async def _send_invite_email(to_email: str, display_name: str, invite_url: str) -> None:
    api_key = os.getenv("RESEND_API_KEY", "")
    from_email = os.getenv("FROM_EMAIL", "plans@voyager.ai")
    if not api_key:
        logger.warning("RESEND_API_KEY not set — skipping invite email to %s", to_email)
        return
    try:
        import resend
        resend.api_key = api_key
        html = (
            f"<p>Hi {display_name},</p>"
            f"<p>You have been invited to collaborate on a Voyager AI trip plan.</p>"
            f"<p><a href='{invite_url}' style='background:#000;color:#fff;padding:10px 20px;"
            f"text-decoration:none;font-weight:bold;'>View Trip Plan</a></p>"
            f"<p style='color:#666;font-size:12px;'>This invite expires in 7 days.</p>"
        )
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: resend.Emails.send({
                "from": f"Voyager AI <{from_email}>",
                "to": [to_email],
                "subject": "You've been invited to a Voyager AI trip plan",
                "html": html,
            }),
        )
        logger.info("Invite email sent to %s", to_email)
    except Exception as exc:
        logger.warning("Failed to send invite email to %s: %s", to_email, exc)


@router.get("/{request_id}/collaborators")
async def list_collaborators(request_id: str):
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, display_name, role, joined_at, created_at FROM plan_collaborators WHERE request_id=$1",
            uuid.UUID(request_id),
        )
    return [dict(r) for r in rows]


@router.delete("/{request_id}/collaborators/{collaborator_id}")
async def remove_collaborator(request_id: str, collaborator_id: str):
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        result = await conn.execute(
            "DELETE FROM plan_collaborators WHERE id=$1 AND request_id=$2",
            uuid.UUID(collaborator_id),
            uuid.UUID(request_id),
        )
    if result == "DELETE 0":
        raise HTTPException(status_code=404, detail="Collaborator not found")
    return {"deleted": collaborator_id}


@router.get("/invites/{token}")
async def resolve_invite(token: str):
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT c.id, c.request_id, c.display_name, c.role, c.invite_expires_at, t.status
            FROM plan_collaborators c
            JOIN trip_requests t ON t.id = c.request_id
            WHERE c.invite_token=$1
            """,
            token,
        )
    if not row:
        raise HTTPException(status_code=404, detail="Invite not found or already used")
    if row["invite_expires_at"] and row["invite_expires_at"] < datetime.now(tz=timezone.utc):
        raise HTTPException(status_code=410, detail="Invite link has expired")
    return {
        "collaborator_id": str(row["id"]),
        "request_id": str(row["request_id"]),
        "display_name": row["display_name"],
        "role": row["role"],
        "plan_status": row["status"],
    }


@router.post("/{request_id}/cost-split", response_model=CostSplitResponse)
async def compute_cost_split(request_id: str):
    r = await get_redis()
    store = PlanStateStore(r)
    plan = await store.read(request_id)

    if not plan:
        try:
            request_uuid = uuid.UUID(request_id)
        except ValueError:
            request_uuid = None

        if request_uuid:
            pool = await get_db_pool()
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT plan_state
                    FROM itineraries
                    WHERE request_id=$1
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    request_uuid,
                )
            plan = _plan_dict(row["plan_state"]) if row else None

    if not plan or plan.get("status") not in {"complete", "complete_with_gap", "degraded"}:
        raise HTTPException(status_code=404, detail="Completed plan not found")

    constraints = plan.get("constraints") or {}
    travelers = max(1, int(constraints.get("travelers") or 1))
    budget = plan.get("budget_breakdown") or {}
    total = float(budget.get("estimated_total", 0))
    budget_obj = constraints.get("budget") or {}
    currency = budget_obj.get("currency", "USD") if budget_obj else "USD"

    categories = ["stay", "transport", "food", "activities", "buffer"]
    breakdown: dict[str, float] = {}
    for cat in categories:
        val = budget.get(cat)
        if isinstance(val, (int, float)) and val > 0:
            breakdown[cat] = round(val / travelers, 2)

    per_person = round(total / travelers, 2)

    return CostSplitResponse(
        total_estimated=total,
        currency=currency,
        travelers=travelers,
        per_person=per_person,
        breakdown=breakdown,
    )


@router.get("/{request_id}/proposals")
async def list_proposals(request_id: str, status: Optional[str] = None):
    """List constraint proposals for a plan, optionally filtered by status."""
    pool = await get_db_pool()
    query = """
        SELECT id, proposed_by_name, field, old_value, new_value, status, created_at
        FROM constraint_proposals
        WHERE request_id=$1
    """
    params: list = [uuid.UUID(request_id)]
    if status:
        query += " AND status=$2"
        params.append(status)
    query += " ORDER BY created_at DESC"
    async with pool.acquire() as conn:
        rows = await conn.fetch(query, *params)
    return [dict(r) for r in rows]


@router.post("/{request_id}/proposals")
async def create_proposal(request_id: str, body: ProposalRequest):
    pool = await get_db_pool()
    proposal_id = str(uuid.uuid4())

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, cities, budget_amount, duration_days, preferences, avoidances
            FROM trip_requests
            WHERE id=$1
            """,
            uuid.UUID(request_id),
        )
        if not row:
            raise HTTPException(status_code=404, detail="Plan not found")

        itinerary_row = await conn.fetchrow(
            """
            SELECT plan_state
            FROM itineraries
            WHERE request_id=$1
            ORDER BY created_at DESC
            LIMIT 1
            """,
            uuid.UUID(request_id),
        )
        plan = _plan_dict(itinerary_row["plan_state"]) if itinerary_row else {}
        old_value = _constraint_value(plan, row, body.field)

        await conn.execute(
            """
            INSERT INTO constraint_proposals
              (id, request_id, proposed_by_name, field, old_value, new_value)
            VALUES ($1, $2, $3, $4, $5::jsonb, $6::jsonb)
            """,
            uuid.UUID(proposal_id),
            uuid.UUID(request_id),
            body.proposed_by_name,
            body.field,
            json.dumps(old_value),
            json.dumps(body.new_value),
        )

    return {"proposal_id": proposal_id, "status": "pending"}


@router.patch("/{request_id}/proposals/{proposal_id}")
async def review_proposal(request_id: str, proposal_id: str, body: ProposalReviewRequest):
    pool = await get_db_pool()
    new_status = "accepted" if body.action == "accept" else "rejected"

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT field, new_value, status FROM constraint_proposals WHERE id=$1 AND request_id=$2",
            uuid.UUID(proposal_id),
            uuid.UUID(request_id),
        )
        if not row:
            raise HTTPException(status_code=404, detail="Proposal not found")
        if row["status"] != "pending":
            raise HTTPException(status_code=409, detail=f"Proposal already {row['status']}")

        await conn.execute(
            "UPDATE constraint_proposals SET status=$1, reviewed_at=now() WHERE id=$2",
            new_status,
            uuid.UUID(proposal_id),
        )

        # If accepted, apply the constraint change
        if new_status == "accepted":
            new_value = _json_value(row["new_value"])
            field = row["field"]
            itinerary_row = await conn.fetchrow(
                """
                SELECT id, plan_state
                FROM itineraries
                WHERE request_id=$1
                ORDER BY created_at DESC
                LIMIT 1
                """,
                uuid.UUID(request_id),
            )
            if itinerary_row and itinerary_row["plan_state"]:
                plan = _plan_dict(itinerary_row["plan_state"])
                constraints = plan.setdefault("constraints", {})
                if field == "budget_amount":
                    budget = constraints.get("budget")
                    if not isinstance(budget, dict):
                        budget = {"currency": "USD"}
                    budget["amount"] = new_value
                    constraints["budget"] = budget
                else:
                    constraints[field] = new_value
                await conn.execute(
                    "UPDATE itineraries SET plan_state=$1::jsonb, updated_at=now() WHERE id=$2",
                    json.dumps(plan),
                    itinerary_row["id"],
                )
            await _update_trip_constraint(conn, request_id, field, new_value)

    return {"proposal_id": proposal_id, "status": new_status}
