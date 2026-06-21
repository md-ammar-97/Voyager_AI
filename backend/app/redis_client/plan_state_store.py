"""
Redis working state for plan generation.

Key structure (all TTL: 4 hours unless noted):
  plan:{request_id}:state         → full PlanState JSON
  plan:{request_id}:status        → plain string (pending/generating/complete/error)
  plan:{request_id}:agent:{name}  → agent status JSON {status, pct, message}
  plan:{request_id}:updates       → pub/sub channel name (not a key)
"""

import json
from typing import Any, Optional

import redis.asyncio as aioredis

from app.config import get_settings

_redis: aioredis.Redis | None = None

PLAN_TTL = 4 * 3600  # 4 hours


async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        settings = get_settings()
        _redis = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_keepalive=True,
            socket_connect_timeout=10,
            socket_timeout=30,
            retry_on_timeout=True,
            health_check_interval=30,
        )
    return _redis


class PlanStateStore:
    def __init__(self, redis: aioredis.Redis):
        self.r = redis

    # ── Key helpers ───────────────────────────────────────────────────────────

    @staticmethod
    def state_key(request_id: str) -> str:
        return f"plan:{request_id}:state"

    @staticmethod
    def status_key(request_id: str) -> str:
        return f"plan:{request_id}:status"

    @staticmethod
    def agent_key(request_id: str, agent_name: str) -> str:
        return f"plan:{request_id}:agent:{agent_name}"

    @staticmethod
    def channel(request_id: str) -> str:
        return f"plan:{request_id}:updates"

    # ── CRUD ──────────────────────────────────────────────────────────────────

    async def create(self, state_dict: dict) -> None:
        request_id = state_dict["request_id"]
        pipe = self.r.pipeline()
        pipe.set(self.state_key(request_id), json.dumps(state_dict), ex=PLAN_TTL)
        pipe.set(self.status_key(request_id), state_dict.get("status", "pending"), ex=PLAN_TTL)
        await pipe.execute()

    async def read(self, request_id: str) -> Optional[dict]:
        raw = await self.r.get(self.state_key(request_id))
        return json.loads(raw) if raw else None

    async def write_field(self, request_id: str, field: str, value: Any) -> None:
        raw = await self.r.get(self.state_key(request_id))
        if not raw:
            return
        state = json.loads(raw)
        state[field] = value
        await self.r.set(self.state_key(request_id), json.dumps(state), ex=PLAN_TTL)

    async def write_namespace(self, request_id: str, namespace: str, value: Any) -> None:
        """Write a specific namespace (field) within the plan state."""
        await self.write_field(request_id, namespace, value)

    async def set_status(self, request_id: str, status: str) -> None:
        pipe = self.r.pipeline()
        pipe.set(self.status_key(request_id), status, ex=PLAN_TTL)
        # Also update in the full state JSON
        raw = await self.r.get(self.state_key(request_id))
        if raw:
            state = json.loads(raw)
            state["status"] = status
            pipe.set(self.state_key(request_id), json.dumps(state), ex=PLAN_TTL)
        await pipe.execute()

    async def set_agent_status(
        self,
        request_id: str,
        agent_name: str,
        status: str,
        pct: int = 0,
        message: str = "",
    ) -> None:
        payload = json.dumps({"status": status, "pct": pct, "message": message})
        await self.r.set(self.agent_key(request_id, agent_name), payload, ex=PLAN_TTL)

    async def get_agent_status(self, request_id: str, agent_name: str) -> Optional[dict]:
        raw = await self.r.get(self.agent_key(request_id, agent_name))
        return json.loads(raw) if raw else None

    async def refresh_ttl(self, request_id: str) -> None:
        keys = await self.r.keys(f"plan:{request_id}:*")
        if keys:
            pipe = self.r.pipeline()
            for key in keys:
                pipe.expire(key, PLAN_TTL)
            await pipe.execute()

    async def exists(self, request_id: str) -> bool:
        return bool(await self.r.exists(self.state_key(request_id)))
