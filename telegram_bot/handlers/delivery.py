"""
Handles COLLECTING_DELIVERY, AWAITING_EMAIL, and COMPLETE states.
Delivers the formatted itinerary + PDF to the chat.
"""

from __future__ import annotations

import logging
import os
import re

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from ..fsm import ConversationState, RedisConversationStorage
from ..formatters.itinerary import build_messages
from ..formatters.progress import escape_mdv2

logger = logging.getLogger(__name__)
storage = RedisConversationStorage()

API_BASE = os.getenv("VOYAGER_API_BASE_URL", "http://localhost:8000")


def _valid_email(email: str) -> bool:
    return bool(re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email))


is_valid_email = _valid_email  # public alias used by eval tests


async def callback_delivery_telegram(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """User chose to deliver to Telegram — send itinerary directly."""
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id

    await _deliver_to_telegram(chat_id, context)


async def callback_delivery_email(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """User chose email — ask for email address."""
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id

    await storage.update(chat_id, state=ConversationState.AWAITING_EMAIL)
    await query.message.reply_text(
        "📧 Enter your email address:\n_\\(e\\.g\\. you@example\\.com\\)_",
        parse_mode="MarkdownV2",
    )


async def callback_delivery_skip(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id

    await storage.update(chat_id, state=ConversationState.COMPLETE)
    await query.message.reply_text(
        "✓ No problem\\! Your plan is saved\\. Type /start to plan another trip\\.",
        parse_mode="MarkdownV2",
    )


async def handle_awaiting_email(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Process email address in AWAITING_EMAIL state."""
    chat_id = update.effective_chat.id
    fsm = await storage.get(chat_id)

    if fsm.get("state") != ConversationState.AWAITING_EMAIL:
        return

    email = update.message.text.strip()
    if not _valid_email(email):
        await update.message.reply_text(
            "⚠️ That doesn't look like a valid email\\. Try again \\(e\\.g\\. you@example\\.com\\):",
            parse_mode="MarkdownV2",
        )
        return

    request_id = fsm.get("request_id")
    try:
        async with httpx.AsyncClient(base_url=API_BASE, timeout=15) as client:
            r = await client.post(
                f"/api/v1/plans/{request_id}/delivery",
                json={"email": email, "telegram_chat_id": None},
            )
            r.raise_for_status()
    except Exception as exc:
        logger.error("Email delivery request failed: %s", exc)
        await update.message.reply_text(
            "❌ Delivery request failed\\. Please try again later\\.",
            parse_mode="MarkdownV2",
        )
        return

    await storage.update(chat_id, state=ConversationState.COMPLETE)
    await update.message.reply_text(
        f"✅ Done\\! Your itinerary PDF is on its way to {escape_mdv2(email)}\\.",
        parse_mode="MarkdownV2",
    )


async def _deliver_to_telegram(chat_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send formatted itinerary messages + PDF to the chat."""
    fsm = await storage.get(chat_id)
    itinerary = fsm.get("final_itinerary", {})
    request_id = fsm.get("request_id")
    review = itinerary.get("review_verdict", {}) if isinstance(itinerary, dict) else {}

    # Send formatted text messages
    messages = build_messages(itinerary, review)
    for msg in messages:
        try:
            await context.bot.send_message(
                chat_id=chat_id,
                text=msg,
                parse_mode="MarkdownV2",
            )
        except Exception as exc:
            logger.warning("Failed to send itinerary message: %s", exc)

    # Request PDF delivery via backend
    if request_id:
        try:
            async with httpx.AsyncClient(base_url=API_BASE, timeout=15) as client:
                r = await client.post(
                    f"/api/v1/plans/{request_id}/delivery",
                    json={"email": None, "telegram_chat_id": str(chat_id)},
                )
                r.raise_for_status()
        except Exception as exc:
            logger.error("Telegram PDF delivery failed: %s", exc)
            await context.bot.send_message(
                chat_id=chat_id,
                text="⚠️ Could not queue PDF delivery\\. Text itinerary sent above\\.",
                parse_mode="MarkdownV2",
            )

    await storage.update(chat_id, state=ConversationState.COMPLETE)

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Refine this plan", callback_data="action:refine_last")],
        [InlineKeyboardButton("✈️ Plan another trip", callback_data="action:new_plan")],
    ])
    await context.bot.send_message(
        chat_id=chat_id,
        text="🎉 *All done\\!* Enjoy your trip\\.",
        parse_mode="MarkdownV2",
        reply_markup=keyboard,
    )
