"""
B2B API Key Management — Epic B2B.

Endpoints for partner API key lifecycle:
  POST   /api/v1/b2b/api-keys          — create (returns plaintext once, stores hash)
  GET    /api/v1/b2b/api-keys          — list keys for authenticated partner
  DELETE /api/v1/b2b/api-keys/{id}     — revoke a key
  GET    /api/v1/b2b/api-keys/{id}/usage — usage stats

Authentication for these management endpoints: Bearer token from env
(PARTNER_ADMIN_TOKEN) for simplicity in Phase 1. Per-key auth for plan
endpoints is handled by app.middleware.api_key_auth.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.config import get_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/b2b", tags=["b2b"])

KEY_PREFIX_LENGTH = 8  # e.g. "vgr_abc1" shown in listings
PLAINTEXT_PREFIX = "vgr_"  # Voyager API key prefix


# ---------------------------------------------------------------------------
# Auth dependency
# ---------------------------------------------------------------------------

async def require_admin(request: Request) -> None:
    settings = get_settings()
    admin_token = getattr(settings, "partner_admin_token", None)
    if not admin_token:
        raise HTTPException(status_code=503, detail="B2B management is not configured")
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer ") or auth_header[7:] != admin_token:
        raise HTTPException(status_code=401, detail="Invalid admin token")


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class CreateApiKeyRequest(BaseModel):
    name: str
    tier: str = "free"  # free | pro | enterprise
    rate_limit_per_minute: int = 20
    rate_limit_per_day: int = 500
    expires_at: Optional[str] = None  # ISO datetime or None for no expiry


class ApiKeyCreatedResponse(BaseModel):
    id: str
    name: str
    key: str  # PLAINTEXT — only returned once
    key_prefix: str
    tier: str
    rate_limit_per_minute: int
    rate_limit_per_day: int
    created_at: str
    expires_at: Optional[str]


class ApiKeyListItem(BaseModel):
    id: str
    name: str
    key_prefix: str
    tier: str
    rate_limit_per_minute: int
    rate_limit_per_day: int
    is_active: bool
    created_at: str
    expires_at: Optional[str]
    last_used_at: Optional[str]


class ApiKeyUsageResponse(BaseModel):
    id: str
    name: str
    key_prefix: str
    today: dict  # { requests_today, plans_created_today, tokens_used_today }
    last_30_days: dict  # { total_requests, total_plans, total_tokens }


class RevokeResponse(BaseModel):
    id: str
    revoked: bool


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/api-keys", response_model=ApiKeyCreatedResponse, status_code=201,
             dependencies=[Depends(require_admin)])
async def create_api_key(body: CreateApiKeyRequest):
    """
    Create a new partner API key.
    Returns the full plaintext key exactly once — store it securely.
    """
    if body.tier not in ("free", "pro", "enterprise"):
        raise HTTPException(status_code=400, detail="tier must be free, pro, or enterprise")

    key_id = str(uuid.uuid4())
    raw_key = PLAINTEXT_PREFIX + secrets.token_urlsafe(32)
    key_hash = _sha256(raw_key)
    key_prefix = raw_key[:KEY_PREFIX_LENGTH]

    expires_at_dt: Optional[datetime] = None
    if body.expires_at:
        try:
            expires_at_dt = datetime.fromisoformat(body.expires_at.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=400, detail="expires_at must be a valid ISO 8601 datetime")

    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO api_keys (id, name, key_hash, key_prefix, tier,
                    rate_limit_per_minute, rate_limit_per_day, is_active, expires_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, true, $8)
                """,
                uuid.UUID(key_id),
                body.name,
                key_hash,
                key_prefix,
                body.tier,
                body.rate_limit_per_minute,
                body.rate_limit_per_day,
                expires_at_dt,
            )
    except Exception as exc:
        logger.error("create_api_key failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to create API key")

    now = datetime.now(timezone.utc).isoformat()
    return ApiKeyCreatedResponse(
        id=key_id,
        name=body.name,
        key=raw_key,
        key_prefix=key_prefix,
        tier=body.tier,
        rate_limit_per_minute=body.rate_limit_per_minute,
        rate_limit_per_day=body.rate_limit_per_day,
        created_at=now,
        expires_at=body.expires_at,
    )


@router.get("/api-keys", response_model=list[ApiKeyListItem],
            dependencies=[Depends(require_admin)])
async def list_api_keys():
    """List all partner API keys (no plaintext — key_prefix only)."""
    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT k.id, k.name, k.key_prefix, k.tier,
                       k.rate_limit_per_minute, k.rate_limit_per_day,
                       k.is_active, k.created_at, k.expires_at,
                       MAX(u.date) AS last_used_at
                FROM api_keys k
                LEFT JOIN api_key_usage u ON u.api_key_id = k.id
                GROUP BY k.id
                ORDER BY k.created_at DESC
                """
            )
    except Exception as exc:
        logger.error("list_api_keys failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to list API keys")

    return [
        ApiKeyListItem(
            id=str(r["id"]),
            name=r["name"],
            key_prefix=r["key_prefix"],
            tier=r["tier"],
            rate_limit_per_minute=r["rate_limit_per_minute"],
            rate_limit_per_day=r["rate_limit_per_day"],
            is_active=r["is_active"],
            created_at=r["created_at"].isoformat() if r["created_at"] else "",
            expires_at=r["expires_at"].isoformat() if r["expires_at"] else None,
            last_used_at=r["last_used_at"].isoformat() if r["last_used_at"] else None,
        )
        for r in rows
    ]


@router.delete("/api-keys/{key_id}", response_model=RevokeResponse,
               dependencies=[Depends(require_admin)])
async def revoke_api_key(key_id: str):
    """Revoke (soft-delete) an API key by setting is_active=false."""
    try:
        uuid.UUID(key_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid key_id format")

    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            result = await conn.execute(
                "UPDATE api_keys SET is_active=false, updated_at=now() WHERE id=$1 AND is_active=true",
                uuid.UUID(key_id),
            )
        if result == "UPDATE 0":
            raise HTTPException(status_code=404, detail="API key not found or already revoked")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("revoke_api_key failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to revoke API key")

    return RevokeResponse(id=key_id, revoked=True)


@router.get("/api-keys/{key_id}/usage", response_model=ApiKeyUsageResponse,
            dependencies=[Depends(require_admin)])
async def get_api_key_usage(key_id: str):
    """Return daily + 30-day aggregate usage stats for an API key."""
    try:
        uuid.UUID(key_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid key_id format")

    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            key_row = await conn.fetchrow(
                "SELECT id, name, key_prefix FROM api_keys WHERE id=$1",
                uuid.UUID(key_id),
            )
            if not key_row:
                raise HTTPException(status_code=404, detail="API key not found")

            today_row = await conn.fetchrow(
                """
                SELECT COALESCE(requests_count, 0) AS requests_today,
                       COALESCE(plans_created, 0) AS plans_created_today,
                       COALESCE(tokens_used, 0) AS tokens_used_today
                FROM api_key_usage
                WHERE api_key_id=$1 AND date=CURRENT_DATE
                """,
                uuid.UUID(key_id),
            )

            agg_row = await conn.fetchrow(
                """
                SELECT COALESCE(SUM(requests_count), 0) AS total_requests,
                       COALESCE(SUM(plans_created), 0) AS total_plans,
                       COALESCE(SUM(tokens_used), 0) AS total_tokens
                FROM api_key_usage
                WHERE api_key_id=$1 AND date >= CURRENT_DATE - INTERVAL '30 days'
                """,
                uuid.UUID(key_id),
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("get_api_key_usage failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to fetch usage stats")

    today = {
        "requests_today": int(today_row["requests_today"]) if today_row else 0,
        "plans_created_today": int(today_row["plans_created_today"]) if today_row else 0,
        "tokens_used_today": int(today_row["tokens_used_today"]) if today_row else 0,
    }
    last_30 = {
        "total_requests": int(agg_row["total_requests"]) if agg_row else 0,
        "total_plans": int(agg_row["total_plans"]) if agg_row else 0,
        "total_tokens": int(agg_row["total_tokens"]) if agg_row else 0,
    }

    return ApiKeyUsageResponse(
        id=key_id,
        name=key_row["name"],
        key_prefix=key_row["key_prefix"],
        today=today,
        last_30_days=last_30,
    )


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
