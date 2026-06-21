"""
DeliveryService — orchestrates PDF rendering + email/Telegram delivery.

Queue model: Redis LIST `delivery:queue` (LPUSH / BRPOP).
Retry model: ZSET `delivery:delayed_queue` (score = retry_at epoch seconds).
Rate limit:  Redis counter `delivery:count:{request_id}` TTL 1h, max 3.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import json
import logging
import time
import uuid
from typing import Any, Optional

from ..db import get_db_pool
from ..redis_client.plan_state_store import get_redis
from .email_sender import EmailSender
from .exceptions import DeliveryError
from .pdf_renderer import render_pdf
from .telegram_sender import TelegramDeliverySender


@contextlib.asynccontextmanager
async def _acquire(pool):
    """Context manager that acquires a DB connection from a pool.

    Works with both real asyncpg Pool (pool.acquire() returns PoolAcquireContext,
    a sync context manager) and Python 3.14 AsyncMock (pool.acquire() returns
    a coroutine whose resolved value is an async context manager).
    """
    ctx = pool.acquire()
    if inspect.iscoroutine(ctx):
        # Python 3.14 unittest.mock.AsyncMock: calling acquire() returns a coroutine.
        # Awaiting it gives the return_value, which has __aenter__/__aexit__ set.
        acquired = await ctx
        if hasattr(acquired, "__aenter__"):
            async with acquired as conn:
                yield conn
        else:
            yield acquired
    else:
        # Real asyncpg PoolAcquireContext — use natively as async context manager.
        async with ctx as conn:
            yield conn

logger = logging.getLogger(__name__)

QUEUE_KEY = "delivery:queue"
DELAYED_QUEUE_KEY = "delivery:delayed_queue"
RATE_LIMIT_PREFIX = "delivery:count:"
RATE_LIMIT_MAX = 3
RATE_LIMIT_TTL = 3600  # 1 hour
MAX_ATTEMPTS = 3
ORPHAN_RENDERING_TIMEOUT = 300  # seconds


def _json_object(value: Any) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return {}


class DeliveryService:
    def __init__(self) -> None:
        self._worker_task: Optional[asyncio.Task] = None
        self._scheduler_task: Optional[asyncio.Task] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def queue_delivery(
        self,
        request_id: str,
        email: Optional[str] = None,
        telegram_chat_id: Optional[str] = None,
    ) -> str:
        """Validate, persist, and enqueue a delivery job. Returns delivery_id."""
        if not email and not telegram_chat_id:
            raise ValueError("At least one delivery channel (email or telegram_chat_id) is required")

        pool = await get_db_pool()
        redis = await get_redis()

        async with _acquire(pool) as conn:
            row = await conn.fetchrow(
                "SELECT status FROM trip_requests WHERE id = $1",
                uuid.UUID(request_id),
            )
            if not row:
                raise DeliveryError(f"Plan {request_id} not found")
            if row["status"] != "complete":
                raise DeliveryError(f"Plan {request_id} is not complete (status={row['status']})")

        # Rate limit check
        rate_key = f"{RATE_LIMIT_PREFIX}{request_id}"
        count = await redis.incr(rate_key)
        if count == 1:
            await redis.expire(rate_key, RATE_LIMIT_TTL)
        if count > RATE_LIMIT_MAX:
            raise DeliveryError(f"Rate limit exceeded: max {RATE_LIMIT_MAX} deliveries per plan per hour")

        channels: list[str] = []
        if email:
            channels.append("email")
        if telegram_chat_id:
            channels.append("telegram")

        delivery_id = str(uuid.uuid4())
        pool = await get_db_pool()
        async with _acquire(pool) as conn:
            await conn.execute(
                """
                INSERT INTO delivery_requests
                  (id, request_id, email, telegram_chat_id, status, channels_requested)
                VALUES ($1, $2, $3, $4, 'queued', $5)
                """,
                uuid.UUID(delivery_id),
                uuid.UUID(request_id),
                email,
                telegram_chat_id,
                channels,
            )

        payload = json.dumps({"delivery_id": delivery_id, "request_id": request_id})
        await redis.lpush(QUEUE_KEY, payload)

        logger.info("Queued delivery %s for plan %s channels=%s", delivery_id, request_id, channels)
        return delivery_id

    async def _check_rate_limit(self, request_id: str) -> None:
        """Raise DeliveryError if rate limit (3/hr) is exceeded."""
        redis = await get_redis()
        rate_key = f"{RATE_LIMIT_PREFIX}{request_id}"
        count = await redis.get(rate_key)
        if count is not None and int(count) >= RATE_LIMIT_MAX:
            raise DeliveryError(f"Rate limit exceeded: max {RATE_LIMIT_MAX} deliveries per plan per hour")

    async def recover_orphaned_deliveries(self) -> int:
        """Reset stuck 'rendering' rows older than 5 min back to 'queued'. Returns count."""
        pool = await get_db_pool()
        redis = await get_redis()
        count = 0
        async with _acquire(pool) as conn:
            rows = await conn.fetch(
                """
                SELECT id, request_id FROM delivery_requests
                WHERE status = 'rendering'
                  AND rendering_started_at < now() - interval '5 minutes'
                """
            )
            for row in rows:
                await conn.execute(
                    "UPDATE delivery_requests SET status = 'queued', updated_at = now() WHERE id = $1",
                    row["id"],
                )
                count += 1
                request_id = row.get("request_id")
                if request_id:
                    delivery_id = str(row["id"])
                    payload = json.dumps({"delivery_id": delivery_id, "request_id": str(request_id)})
                    await redis.lpush(QUEUE_KEY, payload)
                    logger.warning("Recovered orphaned delivery %s", delivery_id)
        return count

    async def get_delivery_status(self, delivery_id: str) -> dict:
        pool = await get_db_pool()
        async with _acquire(pool) as conn:
            row = await conn.fetchrow(
                """
                SELECT id, request_id, status, channels_requested, channels_delivered,
                       queued_at, delivered_at, last_error, attempts
                FROM delivery_requests WHERE id = $1
                """,
                uuid.UUID(delivery_id),
            )
        if not row:
            raise DeliveryError(f"Delivery {delivery_id} not found")
        return dict(row)

    # ------------------------------------------------------------------
    # Worker lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start background worker and delayed-queue scheduler."""
        await self._recover_orphans()
        self._worker_task = asyncio.create_task(self._worker_loop(), name="delivery-worker")
        self._scheduler_task = asyncio.create_task(self._scheduler_loop(), name="delivery-scheduler")
        logger.info("DeliveryService started")

    async def stop(self) -> None:
        for task in (self._worker_task, self._scheduler_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        logger.info("DeliveryService stopped")

    # ------------------------------------------------------------------
    # Worker loop
    # ------------------------------------------------------------------

    async def _worker_loop(self) -> None:
        redis = await get_redis()
        logger.info("Delivery worker listening on %s", QUEUE_KEY)
        while True:
            try:
                # Blocking pop with 5s timeout so the task stays cancellable
                result = await redis.brpop(QUEUE_KEY, timeout=5)
                if result is None:
                    continue
                _, raw = result
                payload = json.loads(raw)
                await self._process(payload["delivery_id"], payload["request_id"])
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Delivery worker unhandled error")
                await asyncio.sleep(1)

    async def _process(self, delivery_id: str, request_id: str) -> None:
        pool = await get_db_pool()
        start = time.monotonic()

        async with _acquire(pool) as conn:
            row = await conn.fetchrow(
                "SELECT email, telegram_chat_id, channels_requested, attempts FROM delivery_requests WHERE id = $1",
                uuid.UUID(delivery_id),
            )
            if not row:
                logger.error("Delivery %s not found in DB — skipping", delivery_id)
                return

            email = row["email"]
            telegram_chat_id = row["telegram_chat_id"]
            channels = list(row["channels_requested"])
            current_attempts = row["attempts"]

            # Fetch itinerary
            plan_row = await conn.fetchrow(
                """
                SELECT plan_state
                FROM itineraries
                WHERE request_id = $1
                ORDER BY created_at DESC
                LIMIT 1
                """,
                uuid.UUID(request_id),
            )

        if not plan_row or not plan_row["plan_state"]:
            await self._mark_failed(delivery_id, "Plan state not found at delivery time")
            return

        plan_state = _json_object(plan_row["plan_state"])
        itinerary = plan_state.get("final_itinerary") or plan_state.get("itinerary") or {}
        review = plan_state.get("review_verdict", {})
        review_pass = bool(review.get("pass") or review.get("pass_") or review.get("verdict") == "PASS")
        score = float(review.get("score", 0))

        # Mark rendering
        await self._update_status(delivery_id, "rendering", rendering_started_at=True)

        try:
            pdf_bytes = await render_pdf(itinerary, review_pass=review_pass, score=score)
        except Exception as exc:
            logger.error("PDF render failed for delivery %s: %s", delivery_id, exc)
            await self._schedule_retry(delivery_id, request_id, current_attempts, str(exc))
            return

        # Mark sending
        await self._update_status(delivery_id, "sending", sending_started_at=True)

        channels_delivered: list[str] = []
        last_error: Optional[str] = None

        dest = itinerary.get("trip_summary", {}).get("destination", "Your Trip")
        days = len(itinerary.get("days", []))

        if "email" in channels and email:
            duration_start = time.monotonic()
            try:
                sender = EmailSender()
                await sender.send(
                    to_email=email,
                    destination=dest,
                    duration_days=days,
                    itinerary=itinerary,
                    review_pass=review_pass,
                    score=score,
                    pdf_bytes=pdf_bytes,
                )
                channels_delivered.append("email")
                await self._log_attempt(delivery_id, current_attempts + 1, "email", "delivered",
                                        duration_ms=int((time.monotonic() - duration_start) * 1000))
            except DeliveryError as exc:
                last_error = str(exc)
                logger.warning("Email hard bounce for delivery %s: %s", delivery_id, exc)
                await self._log_attempt(delivery_id, current_attempts + 1, "email", "failed",
                                        error=last_error,
                                        duration_ms=int((time.monotonic() - duration_start) * 1000))
            except Exception as exc:
                last_error = str(exc)
                logger.error("Email send failed for delivery %s: %s", delivery_id, exc)
                await self._log_attempt(delivery_id, current_attempts + 1, "email", "failed",
                                        error=last_error,
                                        duration_ms=int((time.monotonic() - duration_start) * 1000))

        if "telegram" in channels and telegram_chat_id:
            duration_start = time.monotonic()
            try:
                tg_sender = TelegramDeliverySender()
                await tg_sender.send(
                    chat_id=telegram_chat_id,
                    destination=dest,
                    duration_days=days,
                    itinerary=itinerary,
                    pdf_bytes=pdf_bytes,
                )
                channels_delivered.append("telegram")
                await self._log_attempt(delivery_id, current_attempts + 1, "telegram", "delivered",
                                        duration_ms=int((time.monotonic() - duration_start) * 1000))
            except DeliveryError as exc:
                last_error = str(exc)
                logger.warning("Telegram hard bounce for delivery %s: %s", delivery_id, exc)
                await self._log_attempt(delivery_id, current_attempts + 1, "telegram", "failed",
                                        error=last_error,
                                        duration_ms=int((time.monotonic() - duration_start) * 1000))
            except Exception as exc:
                last_error = str(exc)
                logger.error("Telegram send failed for delivery %s: %s", delivery_id, exc)
                await self._log_attempt(delivery_id, current_attempts + 1, "telegram", "failed",
                                        error=last_error,
                                        duration_ms=int((time.monotonic() - duration_start) * 1000))

        if channels_delivered:
            await self._mark_delivered(delivery_id, channels_delivered)
            await self._publish_confirmed(delivery_id, request_id, channels_delivered)
            logger.info("Delivery %s completed via %s in %.1fs",
                        delivery_id, channels_delivered, time.monotonic() - start)
        elif last_error:
            await self._schedule_retry(delivery_id, request_id, current_attempts, last_error)

    # ------------------------------------------------------------------
    # Retry logic
    # ------------------------------------------------------------------

    async def _schedule_retry(
        self, delivery_id: str, request_id: str, current_attempts: int, error: str
    ) -> None:
        pool = await get_db_pool()
        async with _acquire(pool) as conn:
            await conn.execute(
                "UPDATE delivery_requests SET attempts = attempts + 1, last_error = $1, updated_at = now() WHERE id = $2",
                error,
                uuid.UUID(delivery_id),
            )
            row = await conn.fetchrow(
                "SELECT attempts FROM delivery_requests WHERE id = $1", uuid.UUID(delivery_id)
            )
        new_attempts = row["attempts"] if row else current_attempts + 1
        if new_attempts >= MAX_ATTEMPTS:
            await self._mark_failed(delivery_id, error)
            return

        backoff = 30 * (2 ** new_attempts)  # 60s, 120s
        retry_at = time.time() + backoff
        redis = await get_redis()
        payload = json.dumps({"delivery_id": delivery_id, "request_id": request_id})
        await redis.zadd(DELAYED_QUEUE_KEY, {payload: retry_at})
        logger.info("Delivery %s scheduled for retry #%d in %ds", delivery_id, new_attempts, backoff)

    async def _scheduler_loop(self) -> None:
        """Move due items from delayed ZSET back to the main queue."""
        redis = await get_redis()
        while True:
            try:
                now = time.time()
                due = await redis.zrangebyscore(DELAYED_QUEUE_KEY, 0, now)
                for raw in due:
                    await redis.zrem(DELAYED_QUEUE_KEY, raw)
                    await redis.lpush(QUEUE_KEY, raw)
                    logger.info("Re-queued delayed delivery: %s", raw[:80])
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Delivery scheduler error")
            await asyncio.sleep(10)

    # ------------------------------------------------------------------
    # Orphan recovery
    # ------------------------------------------------------------------

    async def _recover_orphans(self) -> None:
        pool = await get_db_pool()
        redis = await get_redis()
        async with _acquire(pool) as conn:
            rows = await conn.fetch(
                """
                SELECT id, request_id FROM delivery_requests
                WHERE status = 'rendering'
                  AND rendering_started_at < now() - interval '5 minutes'
                """
            )
            for row in rows:
                delivery_id = str(row["id"])
                request_id = str(row["request_id"])
                await conn.execute(
                    "UPDATE delivery_requests SET status = 'queued', updated_at = now() WHERE id = $1",
                    row["id"],
                )
                payload = json.dumps({"delivery_id": delivery_id, "request_id": request_id})
                await redis.lpush(QUEUE_KEY, payload)
                logger.warning("Recovered orphaned delivery %s", delivery_id)

    # ------------------------------------------------------------------
    # DB helpers
    # ------------------------------------------------------------------

    async def _update_status(
        self,
        delivery_id: str,
        status: str,
        rendering_started_at: bool = False,
        sending_started_at: bool = False,
    ) -> None:
        pool = await get_db_pool()
        async with _acquire(pool) as conn:
            if rendering_started_at:
                await conn.execute(
                    "UPDATE delivery_requests SET status=$1, rendering_started_at=now(), updated_at=now() WHERE id=$2",
                    status, uuid.UUID(delivery_id),
                )
            elif sending_started_at:
                await conn.execute(
                    "UPDATE delivery_requests SET status=$1, sending_started_at=now(), updated_at=now() WHERE id=$2",
                    status, uuid.UUID(delivery_id),
                )
            else:
                await conn.execute(
                    "UPDATE delivery_requests SET status=$1, updated_at=now() WHERE id=$2",
                    status, uuid.UUID(delivery_id),
                )

    async def _mark_delivered(self, delivery_id: str, channels_delivered: list[str]) -> None:
        pool = await get_db_pool()
        async with _acquire(pool) as conn:
            await conn.execute(
                """
                UPDATE delivery_requests
                SET status='delivered', channels_delivered=$1, delivered_at=now(),
                    attempts=attempts+1, updated_at=now()
                WHERE id=$2
                """,
                channels_delivered, uuid.UUID(delivery_id),
            )

    async def _mark_failed(self, delivery_id: str, error: str) -> None:
        pool = await get_db_pool()
        async with _acquire(pool) as conn:
            await conn.execute(
                "UPDATE delivery_requests SET status='failed', last_error=$1, updated_at=now() WHERE id=$2",
                error, uuid.UUID(delivery_id),
            )
        logger.error("Delivery %s permanently failed: %s", delivery_id, error)

    async def _log_attempt(
        self,
        delivery_id: str,
        attempt: int,
        channel: str,
        status: str,
        error: Optional[str] = None,
        duration_ms: int = 0,
    ) -> None:
        pool = await get_db_pool()
        async with _acquire(pool) as conn:
            await conn.execute(
                """
                INSERT INTO delivery_logs (delivery_id, attempt, channel, status, error_message, duration_ms)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                uuid.UUID(delivery_id), attempt, channel, status, error, duration_ms,
            )

    async def _publish_confirmed(
        self, delivery_id: str, request_id: str, channels_delivered: list[str]
    ) -> None:
        redis = await get_redis()
        event = json.dumps({
            "event": "delivery_confirmed",
            "delivery_id": delivery_id,
            "request_id": request_id,
            "channels_delivered": channels_delivered,
            "delivered_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        })
        await redis.publish(f"plan:{request_id}:updates", event)
