"""
Redis-backed FSM state storage for the Telegram bot.
Key: tg:fsm:{chat_id}  |  TTL: 24h
Value: JSON-serialized dict with at minimum {"state": str}
"""

from __future__ import annotations

import json
import os
from typing import Optional

import redis.asyncio as aioredis

FSM_KEY_PREFIX = "tg:fsm:"
FSM_TTL = 86400  # 24h


def _redis_url() -> str:
    return os.getenv("REDIS_URL", "redis://localhost:6379/0")


class RedisConversationStorage:
    def __init__(self) -> None:
        self._redis: Optional[aioredis.Redis] = None

    async def _get_redis(self) -> aioredis.Redis:
        if self._redis is None:
            self._redis = aioredis.from_url(_redis_url(), decode_responses=True)
        return self._redis

    def _key(self, chat_id: int | str) -> str:
        return f"{FSM_KEY_PREFIX}{chat_id}"

    async def get(self, chat_id: int | str) -> dict:
        r = await self._get_redis()
        raw = await r.get(self._key(chat_id))
        if not raw:
            return {"state": "IDLE"}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"state": "IDLE"}

    async def set(self, chat_id: int | str, data: dict) -> None:
        r = await self._get_redis()
        await r.setex(self._key(chat_id), FSM_TTL, json.dumps(data))

    async def update(self, chat_id: int | str, **kwargs) -> dict:
        """Merge kwargs into the existing state dict and persist."""
        data = await self.get(chat_id)
        data.update(kwargs)
        await self.set(chat_id, data)
        return data

    async def clear(self, chat_id: int | str) -> None:
        r = await self._get_redis()
        await r.delete(self._key(chat_id))
