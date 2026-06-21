from typing import Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from ..fsm import ConversationState, RedisConversationStorage

storage = RedisConversationStorage()


def get_start_response_for_state(state: ConversationState, last_request_id: Optional[str] = None) -> Optional[dict]:
    """Return the text + inline_keyboard dict for /start based on FSM state. Returns None for IDLE."""
    if state == ConversationState.COMPLETE:
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✈️ New plan", callback_data="action:new_plan"),
                InlineKeyboardButton("✏️ Refine last plan", callback_data="action:refine_last"),
            ]
        ])
        return {
            "text": "Welcome back! Would you like to plan a new trip or refine your last plan?",
            "inline_keyboard": keyboard,
        }
    if state == ConversationState.PLANNING:
        return {
            "text": "⏳ Still planning your trip! Type /cancel to stop, or wait for it to finish.",
            "inline_keyboard": None,
        }
    return None


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    fsm = await storage.get(chat_id)
    current_state = fsm.get("state", "IDLE")

    if current_state == ConversationState.COMPLETE:
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✈️ New plan", callback_data="action:new_plan"),
                InlineKeyboardButton("✏️ Refine last plan", callback_data="action:refine_last"),
            ]
        ])
        await update.message.reply_text(
            "Welcome back\\! What would you like to do?",
            parse_mode="MarkdownV2",
            reply_markup=keyboard,
        )
        return

    if current_state == ConversationState.PLANNING:
        await update.message.reply_text(
            "⏳ Still planning your trip\\! Type /cancel to stop, or wait for it to finish\\.",
            parse_mode="MarkdownV2",
        )
        return

    await storage.set(chat_id, {"state": ConversationState.AWAITING_BRIEF})
    await update.message.reply_text(
        "✈️ *Welcome to Voyager AI\\!*\n\n"
        "Tell me about your dream trip — destination, duration, budget, and any preferences\\.\n\n"
        "_Example: 10 days in Japan, photography focus, \\$3000 budget_",
        parse_mode="MarkdownV2",
    )


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    await storage.clear(chat_id)
    await update.message.reply_text("Cancelled\\. Send /start to begin a new trip\\.", parse_mode="MarkdownV2")


async def callback_new_plan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    await storage.set(chat_id, {"state": ConversationState.AWAITING_BRIEF})
    await query.message.reply_text(
        "Tell me about your next trip\\!",
        parse_mode="MarkdownV2",
    )
