"""Voyager AI Telegram Bot entry point.

Set TELEGRAM_WEBHOOK_URL to a public HTTPS URL such as
https://bot.example.com/webhook. Leave it blank for local long-polling.
"""

from __future__ import annotations

import logging
import os
from urllib.parse import urlparse

from telegram import Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from .fsm import ConversationState, RedisConversationStorage
from .handlers.brief import handle_brief
from .handlers.delivery import (
    callback_delivery_email,
    callback_delivery_skip,
    callback_delivery_telegram,
    handle_awaiting_email,
)
from .handlers.errors import error_handler
from .handlers.planning import (
    callback_confirm_plan,
    callback_edit_field,
    handle_constraint_edit_reply,
)
from .handlers.refine import callback_refine_last, handle_refine_nudge
from .handlers.start import callback_new_plan, cmd_cancel, cmd_start

logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
WEBHOOK_URL = os.getenv("TELEGRAM_WEBHOOK_URL", "")
WEBHOOK_PATH = os.getenv("TELEGRAM_WEBHOOK_PATH", "/webhook")


storage = RedisConversationStorage()


def _choose_update_mode(telegram_webhook_url: str) -> str:
    """Return 'webhook' for a valid HTTPS URL; otherwise use polling."""
    url = (telegram_webhook_url or "").strip()
    if url.startswith("https://"):
        return "webhook"
    return "polling"


def _webhook_url_and_path(telegram_webhook_url: str, telegram_webhook_path: str) -> tuple[str, str]:
    """Return public webhook URL and local url_path for python-telegram-bot."""
    public_url = telegram_webhook_url.strip().rstrip("/")
    path = (telegram_webhook_path or "/webhook").strip() or "/webhook"
    if not path.startswith("/"):
        path = f"/{path}"

    parsed = urlparse(public_url)
    public_path = parsed.path.rstrip("/")
    expected_path = path.rstrip("/")

    if not public_path:
        public_url = f"{public_url}{path}"
    elif public_path != expected_path:
        logger.warning(
            "TELEGRAM_WEBHOOK_URL path %r differs from TELEGRAM_WEBHOOK_PATH %r; using URL path",
            public_path,
            expected_path,
        )
        path = public_path

    return public_url, path.lstrip("/")


async def _dispatch_text(update: Update, context) -> None:
    """Route incoming text messages based on current FSM state."""
    chat_id = update.effective_chat.id
    fsm = await storage.get(chat_id)
    state = fsm.get("state", "IDLE")

    if state == ConversationState.AWAITING_BRIEF:
        await handle_brief(update, context)
    elif state == ConversationState.AWAITING_CONSTRAINTS_CONFIRM and context.user_data.get("editing_field"):
        await handle_constraint_edit_reply(update, context)
    elif state == ConversationState.AWAITING_EMAIL:
        await handle_awaiting_email(update, context)
    elif state == ConversationState.REFINING:
        await handle_refine_nudge(update, context)
    elif state == ConversationState.PLANNING:
        await update.message.reply_text(
            "Still planning your trip. Type /cancel to stop.",
        )
    else:
        await update.message.reply_text("Send /start to plan a new trip.")


def build_application() -> Application:
    if not BOT_TOKEN:
        raise EnvironmentError("TELEGRAM_BOT_TOKEN is not set")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("cancel", cmd_cancel))

    app.add_handler(CallbackQueryHandler(callback_new_plan, pattern="^action:new_plan$"))
    app.add_handler(CallbackQueryHandler(callback_refine_last, pattern="^action:refine_last$"))
    app.add_handler(CallbackQueryHandler(callback_confirm_plan, pattern="^confirm:plan$"))
    app.add_handler(CallbackQueryHandler(callback_edit_field, pattern="^edit:"))
    app.add_handler(CallbackQueryHandler(callback_delivery_email, pattern="^delivery:email$"))
    app.add_handler(CallbackQueryHandler(callback_delivery_telegram, pattern="^delivery:telegram$"))
    app.add_handler(CallbackQueryHandler(callback_delivery_skip, pattern="^delivery:skip$"))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, _dispatch_text))
    app.add_error_handler(error_handler)

    return app


def main() -> None:
    logging.basicConfig(
        level=getattr(logging, os.getenv("LOG_LEVEL", "INFO")),
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    app = build_application()

    if _choose_update_mode(WEBHOOK_URL) == "webhook":
        full_url, webhook_path = _webhook_url_and_path(WEBHOOK_URL, WEBHOOK_PATH)
        webhook_port = int(os.getenv("TELEGRAM_WEBHOOK_PORT", "8443"))
        webhook_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET_TOKEN") or None

        try:
            logger.info(
                "Starting webhook mode: url=%s listen=0.0.0.0:%s path=/%s",
                full_url,
                webhook_port,
                webhook_path,
            )
            app.run_webhook(
                listen="0.0.0.0",
                port=webhook_port,
                url_path=webhook_path,
                webhook_url=full_url,
                bootstrap_retries=3,
                drop_pending_updates=True,
                secret_token=webhook_secret,
            )
        except Exception as exc:
            logger.warning("Webhook startup failed after retries (%s); falling back to long-polling", exc)
            app.run_polling(drop_pending_updates=True)
    else:
        logger.info("No valid TELEGRAM_WEBHOOK_URL; using long-polling")
        app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
