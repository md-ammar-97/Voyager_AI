"""Handles the REFINING state — sends a nudge and transitions back to PLANNING."""

from __future__ import annotations

import logging
import os

import httpx
from telegram import Update
from telegram.ext import ContextTypes

from ..fsm import ConversationState, RedisConversationStorage

logger = logging.getLogger(__name__)
storage = RedisConversationStorage()

API_BASE = os.getenv("VOYAGER_API_BASE_URL", "http://localhost:8000")


async def callback_refine_last(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id

    await storage.update(chat_id, state=ConversationState.REFINING)
    await query.message.reply_text(
        "✏️ What would you like to change?\n\n"
        "_Example: Replace the Kyoto day with Nara, cut food budget by 15%_",
        parse_mode="MarkdownV2",
    )


async def handle_refine_nudge(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    fsm = await storage.get(chat_id)

    if fsm.get("state") != ConversationState.REFINING:
        return

    nudge = update.message.text.strip()
    request_id = fsm.get("request_id")

    await update.message.reply_text("🔄 Refining your plan\\.\\.\\.", parse_mode="MarkdownV2")

    try:
        async with httpx.AsyncClient(base_url=API_BASE, timeout=15) as client:
            r = await client.patch(
                f"/api/v1/plans/{request_id}/refine",
                json={"nudge": nudge},
            )
            r.raise_for_status()
            result = r.json()
    except Exception as exc:
        logger.error("Refine failed: %s", exc)
        await update.message.reply_text(
            "❌ Refinement failed\\. Please try again\\.",
            parse_mode="MarkdownV2",
        )
        return

    new_request_id = result.get("new_request_id")
    from .planning import _sse_consumer

    constraints = fsm.get("constraints", {})
    destination = constraints.get("destination", "your trip")

    from ..formatters.progress import build_progress_message
    initial_text = build_progress_message(destination, {})
    sent = await update.message.reply_text(initial_text, parse_mode="MarkdownV2")

    await storage.update(chat_id,
        state=ConversationState.PLANNING,
        request_id=new_request_id,
        progress_message_id=sent.message_id,
    )

    import asyncio
    asyncio.create_task(
        _sse_consumer(chat_id, new_request_id, sent.message_id, context),
        name=f"sse-refine-{chat_id}",
    )
