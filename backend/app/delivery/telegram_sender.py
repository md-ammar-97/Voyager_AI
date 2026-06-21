"""
Telegram delivery sender — sends itinerary + PDF to a chat via Bot API.
403 'Forbidden' (bot not started by user) is a hard bounce — NOT retried.
"""

from __future__ import annotations

import logging
import os

from .exceptions import DeliveryError

logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_API_BASE = "https://api.telegram.org"

_HARD_TG_CODES = {400, 403}


def is_hard_telegram_error(status_code: int) -> bool:
    """Return True for Telegram errors that must NOT be retried (bot blocked / chat not found)."""
    return status_code in _HARD_TG_CODES


class TelegramDeliverySender:
    def __init__(self) -> None:
        if not BOT_TOKEN:
            raise EnvironmentError("TELEGRAM_BOT_TOKEN is not set")
        self._token = BOT_TOKEN

    async def send(
        self,
        chat_id: str,
        destination: str,
        duration_days: int,
        itinerary: dict,
        pdf_bytes: bytes,
    ) -> None:
        import aiohttp

        summary_text = self._build_summary(destination, duration_days, itinerary)
        base_url = f"{TELEGRAM_API_BASE}/bot{self._token}"

        async with aiohttp.ClientSession() as session:
            # Send text summary first
            send_url = f"{base_url}/sendMessage"
            payload = {
                "chat_id": chat_id,
                "text": summary_text,
                "parse_mode": "MarkdownV2",
            }
            async with session.post(send_url, json=payload) as resp:
                body = await resp.json()
                if not body.get("ok"):
                    self._handle_error(body, chat_id)

            # Send PDF as document
            doc_url = f"{base_url}/sendDocument"
            filename = f"{destination.replace(' ', '_')}_itinerary.pdf"
            caption = f"📄 Your complete {destination} itinerary — PDF version"

            form = aiohttp.FormData()
            form.add_field("chat_id", str(chat_id))
            form.add_field("caption", caption)
            form.add_field(
                "document",
                pdf_bytes,
                filename=filename,
                content_type="application/pdf",
            )
            async with session.post(doc_url, data=form) as resp:
                body = await resp.json()
                if not body.get("ok"):
                    self._handle_error(body, chat_id)

        logger.info("Telegram delivery sent to chat_id=%s (%s)", chat_id, destination)

    def _handle_error(self, body: dict, chat_id: str) -> None:
        code = body.get("error_code", 0)
        description = body.get("description", "Unknown error")
        if code == 403:
            err = DeliveryError(f"Telegram 403 — bot not started by user (chat_id={chat_id}): {description}")
            err.hard_bounce = True
            raise err
        if code == 400 and "chat not found" in description.lower():
            err = DeliveryError(f"Telegram 400 — chat not found (chat_id={chat_id}): {description}")
            err.hard_bounce = True
            raise err
        raise RuntimeError(f"Telegram API error {code}: {description}")

    def _build_summary(self, destination: str, duration_days: int, itinerary: dict) -> str:
        summary = itinerary.get("trip_summary", {})
        total = summary.get("estimated_total", 0)
        cities = summary.get("cities", [destination])
        cities_str = ", ".join(cities) if isinstance(cities, list) else str(cities)

        def esc(text: str) -> str:
            special = r"_*[]()~`>#+-=|{}.!"
            return "".join(f"\\{c}" if c in special else c for c in str(text))

        lines = [
            f"🌏 *{esc(destination)}*",
            f"{esc(duration_days)}\\-day itinerary",
            f"Cities: {esc(cities_str)}",
            f"Est\\. Total: ${esc(f'{total:.0f}')}",
            "",
            "Your full itinerary PDF is attached below\\.",
        ]
        return "\n".join(lines)
