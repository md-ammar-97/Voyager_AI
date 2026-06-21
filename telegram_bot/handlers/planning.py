"""
Handles constraint editing callbacks and the PLANNING state with live SSE progress.

Constraint edits (callbacks edit:budget / edit:cities / edit:duration):
  - Ask user to type a new value, transition to a sub-state
  - On user reply, PATCH /api/v1/plans/{request_id}/constraints then re-show confirmation

PLANNING state:
  - After confirm:plan callback, POST /api/v1/plans/{request_id} (already created, just start SSE)
  - Send initial progress message, store message_id
  - Spawn asyncio.Task consuming SSE from /api/v1/plans/{request_id}/stream
  - Edit message with 2s debounce (Telegram 20 edits/min limit)
  - On plan_complete → store itinerary, transition to COLLECTING_DELIVERY
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Optional

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from ..fsm import ConversationState, RedisConversationStorage
from ..formatters.progress import build_progress_message, build_complete_message, escape_mdv2

logger = logging.getLogger(__name__)
storage = RedisConversationStorage()

API_BASE = os.getenv("VOYAGER_API_BASE_URL", "http://localhost:8000")

SSE_MAX_RETRIES = 3
SSE_RETRY_DELAYS = [1, 2, 4]  # seconds per retry attempt (exponential backoff)

# Active SSE tasks: chat_id → asyncio.Task
_sse_tasks: dict[int, asyncio.Task] = {}


def _extract_retry_after(body: dict) -> int:
    """Extract retry_after seconds from a Telegram 429 response body."""
    params = body.get("parameters", {})
    if "retry_after" in params:
        return int(params["retry_after"])
    description = body.get("description", "")
    import re
    m = re.search(r"retry after (\d+)", description, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return 30  # safe default


async def callback_confirm_plan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id

    fsm = await storage.get(chat_id)
    if fsm.get("state") != ConversationState.AWAITING_CONSTRAINTS_CONFIRM:
        return

    request_id = fsm.get("request_id")
    constraints = fsm.get("constraints", {})
    destination = constraints.get("destination", "your trip")

    # Send initial progress message
    initial_text = build_progress_message(destination, {})
    sent = await query.message.reply_text(initial_text, parse_mode="MarkdownV2")

    await storage.update(chat_id,
        state=ConversationState.PLANNING,
        progress_message_id=sent.message_id,
    )

    # Start SSE consumer task
    task = asyncio.create_task(
        _sse_consumer(chat_id, request_id, sent.message_id, context),
        name=f"sse-{chat_id}",
    )
    _sse_tasks[chat_id] = task


async def callback_edit_field(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    field = query.data.split(":")[1]  # budget / cities / duration

    prompts = {
        "budget": "Enter new total budget in USD \\(e\\.g\\. 3000\\):",
        "cities": "Enter cities separated by commas \\(e\\.g\\. Tokyo, Kyoto, Osaka\\):",
        "duration": "Enter number of days \\(e\\.g\\. 10\\):",
    }
    context.user_data["editing_field"] = field
    await query.message.reply_text(prompts.get(field, "Enter new value:"), parse_mode="MarkdownV2")


async def handle_constraint_edit_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Called when user replies during AWAITING_CONSTRAINTS_CONFIRM with an edit."""
    chat_id = update.effective_chat.id
    field = context.user_data.pop("editing_field", None)
    if not field:
        return

    fsm = await storage.get(chat_id)
    request_id = fsm.get("request_id")
    text = update.message.text.strip()

    patch: dict = {}
    if field == "budget":
        try:
            patch = {"budget_amount": float(text.replace(",", "").replace("$", ""))}
        except ValueError:
            await update.message.reply_text("⚠️ Please enter a number like 3000", parse_mode="MarkdownV2")
            return
    elif field == "cities":
        patch = {"cities": [c.strip() for c in text.split(",") if c.strip()]}
    elif field == "duration":
        try:
            patch = {"duration_days": int(text)}
        except ValueError:
            await update.message.reply_text("⚠️ Please enter a whole number like 10", parse_mode="MarkdownV2")
            return

    try:
        async with httpx.AsyncClient(base_url=API_BASE, timeout=10) as client:
            r = await client.patch(f"/api/v1/plans/{request_id}/constraints", json=patch)
            r.raise_for_status()
            updated = r.json()
    except Exception as exc:
        logger.error("Constraint patch failed: %s", exc)
        await update.message.reply_text("❌ Could not update\\. Please try again\\.", parse_mode="MarkdownV2")
        return

    new_constraints = updated.get("constraints", {})
    await storage.update(chat_id, constraints=new_constraints)

    # Re-show confirmation
    constraints = new_constraints
    dest = escape_mdv2(constraints.get("destination", "Unknown"))
    days = escape_mdv2(str(constraints.get("duration_days", "?")))
    budget = constraints.get("budget_amount")
    budget_str = escape_mdv2(f"${budget:.0f}" if budget else "flexible")
    cities_list = constraints.get("cities", [])
    cities = escape_mdv2(", ".join(cities_list) if cities_list else "TBD")

    summary = (
        f"📋 *Updated Trip Summary*\n\n"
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


# ── SSE consumer ──────────────────────────────────────────────────────────────

async def _sse_consumer(
    chat_id: int,
    request_id: str,
    message_id: int,
    context: ContextTypes.DEFAULT_TYPE,
    retry: int = 0,
) -> None:
    """Consumes SSE events and edits the progress message with 2s debounce."""
    fsm = await storage.get(chat_id)
    destination = fsm.get("constraints", {}).get("destination", "your trip")

    agent_states: dict[str, dict] = {}
    budget_ticks: dict[str, str] = {}
    pending_update: Optional[str] = None
    last_edit_time: float = 0.0

    async def flush_edit(text: str) -> None:
        nonlocal last_edit_time
        try:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                parse_mode="MarkdownV2",
            )
            last_edit_time = time.monotonic()
        except Exception as exc:
            # Ignore "message not modified" errors silently
            if "not modified" not in str(exc).lower():
                logger.warning("edit_message_text failed: %s", exc)

    url = f"{API_BASE}/api/v1/plans/{request_id}/stream"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5)) as client:
            async with client.stream("GET", url) as response:
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        continue

                    event_type = event.get("event", event.get("type", ""))
                    data = event.get("data", event)

                    if event_type == "agent_update":
                        agent_name = data.get("agent", "")
                        agent_states[agent_name] = {
                            "status": data.get("status", "running"),
                            "message": data.get("message", ""),
                            "progress": data.get("progress_pct"),
                        }

                    elif event_type == "budget_tick":
                        budget_ticks["Stay"] = f"~${data.get('stay', 0):.0f}/night"
                        if data.get("transport"):
                            budget_ticks["Transport"] = f"${data.get('transport', 0):.0f}"

                    elif event_type == "repair_start":
                        pending_update = build_progress_message(
                            destination, agent_states, budget_ticks,
                            repair_info=f"Repair attempt {data.get('attempt', 1)}: {data.get('agent', '')}",
                        )

                    elif event_type in ("plan_complete", "review_complete"):
                        itinerary = data.get("final_itinerary", {})
                        ts = itinerary.get("trip_summary", {}) if itinerary else {}
                        total = ts.get("estimated_total", 0)
                        complete_text = build_complete_message(destination, total)
                        await flush_edit(complete_text)

                        if event_type == "plan_complete":
                            await storage.update(chat_id,
                                state=ConversationState.COLLECTING_DELIVERY,
                                final_itinerary=itinerary,
                            )
                            await _prompt_delivery(chat_id, context)
                            return

                        pending_update = build_progress_message(destination, agent_states, budget_ticks)

                    elif event_type == "error":
                        await context.bot.edit_message_text(
                            chat_id=chat_id,
                            message_id=message_id,
                            text=f"❌ {escape_mdv2(data.get('message', 'An error occurred'))}",
                            parse_mode="MarkdownV2",
                        )
                        return
                    else:
                        pending_update = build_progress_message(destination, agent_states, budget_ticks)

                    # Debounce: only edit if ≥2s since last edit
                    if pending_update is not None:
                        now = time.monotonic()
                        if now - last_edit_time >= 2.0:
                            await flush_edit(pending_update)
                            pending_update = None

    except httpx.ConnectError:
        if retry < 3:
            wait = 2 ** retry
            logger.warning("SSE disconnected for chat %s, retry %d in %ds", chat_id, retry + 1, wait)
            await asyncio.sleep(wait)
            await _sse_consumer(chat_id, request_id, message_id, context, retry + 1)
        else:
            # Fall back to polling
            await _poll_fallback(chat_id, request_id, message_id, context, destination)


async def _poll_fallback(
    chat_id: int,
    request_id: str,
    message_id: int,
    context: ContextTypes.DEFAULT_TYPE,
    destination: str,
) -> None:
    """Polling fallback when SSE is unavailable."""
    for _ in range(60):  # max 5 minutes of polling
        await asyncio.sleep(5)
        try:
            async with httpx.AsyncClient(base_url=API_BASE, timeout=10) as client:
                r = await client.get(f"/api/v1/plans/{request_id}")
                r.raise_for_status()
                plan = r.json()
        except Exception:
            continue

        status = plan.get("status", "")
        if status == "complete":
            itinerary = plan.get("final_itinerary", {})
            ts = itinerary.get("trip_summary", {}) if itinerary else {}
            total = ts.get("estimated_total", 0)
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=build_complete_message(destination, total),
                parse_mode="MarkdownV2",
            )
            await storage.update(chat_id,
                state=ConversationState.COLLECTING_DELIVERY,
                final_itinerary=itinerary,
            )
            await _prompt_delivery(chat_id, context)
            return

    # Timeout
    await context.bot.edit_message_text(
        chat_id=chat_id,
        message_id=message_id,
        text="⚠️ Plan generation is taking longer than expected\\. Try /start to check again\\.",
        parse_mode="MarkdownV2",
    )


async def _prompt_delivery(chat_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📧 Email me this plan", callback_data="delivery:email"),
            InlineKeyboardButton("📱 Send to Telegram", callback_data="delivery:telegram"),
        ],
        [InlineKeyboardButton("Skip →", callback_data="delivery:skip")],
    ])
    await context.bot.send_message(
        chat_id=chat_id,
        text="📨 *Send Your Itinerary*\n\nWould you like a copy of your itinerary?",
        parse_mode="MarkdownV2",
        reply_markup=keyboard,
    )
