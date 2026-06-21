"""
SSE event publisher. Agents call publish_event() to push typed events
to the Redis pub/sub channel for a given request_id. The SSE endpoint
subscribes and forwards to the connected browser client.
"""

import json


from .plan_state_store import get_redis


async def publish_event(request_id: str, event: dict) -> None:
    r = await get_redis()
    channel = f"plan:{request_id}:updates"
    await r.publish(channel, json.dumps(event))
