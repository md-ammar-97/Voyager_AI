"""
API Key Authentication Middleware — Epic B2B.

Validates `Authorization: Bearer vgr_<key>` on requests to /api/v1/* when
a B2B key is presented. If no Authorization header is present, falls through
to the default unauthenticated path (session-based plans still work).

On a valid key:
  - Sets request.state.api_key_id
  - Sets request.state.api_key_tier
  - Enforces per-minute rate limit via Redis sliding window
  - Increments daily usage counter in api_key_usage

On invalid / revoked key: returns 401.
On rate limit exceeded: returns 429 with Retry-After header.
"""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from typing import Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

_PROTECTED_PREFIX = "/api/v1/"
_BEARER_PREFIX = "Bearer vgr_"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ApiKeyAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        auth_header = request.headers.get("Authorization", "")

        # Only intercept requests that present a B2B key on protected routes
        if not auth_header.startswith("Bearer vgr_"):
            return await call_next(request)

        if not request.url.path.startswith(_PROTECTED_PREFIX):
            return await call_next(request)

        raw_key = auth_header[len("Bearer "):]
        key_hash = _sha256(raw_key)

        key_row = await _lookup_key(key_hash)
        if key_row is None:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or revoked API key"},
            )

        key_id: str = str(key_row["id"])
        tier: str = key_row["tier"]
        rate_limit_per_minute: int = key_row["rate_limit_per_minute"]

        # Rate limit check
        allowed, retry_after = await _check_rate_limit(key_id, rate_limit_per_minute)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. See Retry-After header."},
                headers={"Retry-After": str(retry_after)},
            )

        # Attach auth context to request state
        request.state.api_key_id = key_id
        request.state.api_key_tier = tier

        response = await call_next(request)

        # Fire-and-forget usage increment (best effort)
        try:
            await _increment_usage(key_id)
        except Exception as exc:
            logger.debug("Usage increment failed (non-critical): %s", exc)

        return response


async def _lookup_key(key_hash: str) -> Optional[dict]:
    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, tier, rate_limit_per_minute, rate_limit_per_day, is_active
                FROM api_keys
                WHERE key_hash=$1
                  AND is_active=true
                  AND (expires_at IS NULL OR expires_at > now())
                """,
                key_hash,
            )
        return dict(row) if row else None
    except Exception as exc:
        logger.error("API key lookup failed: %s", exc)
        return None


async def _check_rate_limit(key_id: str, limit_per_minute: int) -> tuple[bool, int]:
    """
    Sliding window rate limiter using Redis.
    Key: rate:{key_id}  — ZSET where score = epoch seconds of request.
    Window: 60 seconds.
    Returns (allowed, retry_after_seconds).
    """
    try:
        from app.redis_client.plan_state_store import get_redis
        r = await get_redis()
        now = time.time()
        window_start = now - 60.0
        redis_key = f"rate:{key_id}"

        pipe = r.pipeline()
        pipe.zremrangebyscore(redis_key, "-inf", window_start)
        pipe.zadd(redis_key, {str(now): now})
        pipe.zcard(redis_key)
        pipe.expire(redis_key, 120)
        results = await pipe.execute()
        current_count = results[2]

        if current_count > limit_per_minute:
            # Find oldest entry to compute retry_after
            oldest = await r.zrange(redis_key, 0, 0, withscores=True)
            if oldest:
                oldest_ts = oldest[0][1]
                retry_after = max(1, int(oldest_ts + 60 - now))
            else:
                retry_after = 60
            return False, retry_after

        return True, 0
    except Exception as exc:
        logger.warning("Rate limit check failed (permitting): %s", exc)
        return True, 0


async def _increment_usage(key_id: str) -> None:
    from app.db import get_db_pool
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO api_key_usage (api_key_id, date, requests_count)
            VALUES ($1, CURRENT_DATE, 1)
            ON CONFLICT (api_key_id, date) DO UPDATE
            SET requests_count = api_key_usage.requests_count + 1,
                updated_at = now()
            """,
            uuid.UUID(key_id),
        )
