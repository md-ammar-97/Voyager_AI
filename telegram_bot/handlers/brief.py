"""
Handles the AWAITING_BRIEF state — parses user text as a trip brief,
calls the API to get constraints, then shows the confirmation inline keyboard.
"""

from __future__ import annotations

import logging
import os

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from ..fsm import ConversationState, RedisConversationStorage
from ..formatters import escape_mdv2

logger = logging.getLogger(__name__)
storage = RedisConversationStorage()

API_BASE = os.getenv("VOYAGER_API_BASE_URL", "http://localhost:8000")


async def handle_brief(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    fsm = await storage.get(chat_id)

    if fsm.get("state") != ConversationState.AWAITING_BRIEF:
        return  # Not in the right state

    brief = update.message.text.strip()
    if not brief:
        return

    await update.message.reply_text("🔍 Parsing your trip brief\\.\\.\\.", parse_mode="MarkdownV2")

    try:
        async with httpx.AsyncClient(base_url=API_BASE, timeout=30) as client:
            r = await client.post("/api/v1/plans", json={"user_brief": brief})
            r.raise_for_status()
            plan = r.json()
    except Exception as exc:
        logger.error("Failed to parse brief for chat %s: %s", chat_id, exc)
        await update.message.reply_text(
            "❌ Couldn't reach Voyager AI\\. Please try again in a moment\\.",
            parse_mode="MarkdownV2",
        )
        return

    if plan.get("status") == "impossible_brief":
        proposals = plan.get("counter_proposals", [])
        msg = f"⚠️ *{escape_mdv2(plan.get('feasibility_note', 'That brief is not feasible.'))}*\n\n"
        if proposals:
            msg += "Here are some alternatives:\n"
            for p in proposals[:3]:
                msg += f"• {escape_mdv2(str(p.get('summary', p)))}\n"
        msg += "\nSend a new brief to try again\\."
        await update.message.reply_text(msg, parse_mode="MarkdownV2")
        return

    constraints = plan.get("constraints", {})
    request_id = plan.get("request_id")

    await storage.set(chat_id, {
        "state": ConversationState.AWAITING_CONSTRAINTS_CONFIRM,
        "request_id": request_id,
        "constraints": constraints,
        "brief": brief,
    })

    dest = escape_mdv2(constraints.get("destination", "Unknown"))
    days = escape_mdv2(str(constraints.get("duration_days", "?")))
    budget = constraints.get("budget_amount")
    budget_str = escape_mdv2(f"${budget:.0f}" if budget else "flexible")
    cities_list = constraints.get("cities", [])
    cities = escape_mdv2(", ".join(cities_list) if cities_list else "TBD")

    summary = (
        f"📋 *Trip Summary*\n\n"
        f"🌍 *Destination:* {dest}\n"
        f"📅 *Duration:* {days} days\n"
        f"💰 *Budget:* {budget_str}\n"
        f"🏙️ *Cities:* {cities}\n\n"
        "Does this look right?"
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Confirm & Plan", callback_data="confirm:plan")],
        [
            InlineKeyboardButton("✏️ Edit Budget", callback_data="edit:budget"),
            InlineKeyboardButton("✏️ Edit Cities", callback_data="edit:cities"),
        ],
        [InlineKeyboardButton("✏️ Edit Duration", callback_data="edit:duration")],
    ])

    await update.message.reply_text(summary, parse_mode="MarkdownV2", reply_markup=keyboard)
