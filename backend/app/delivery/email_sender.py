"""
Email delivery via Resend SDK.
Hard bounces (HTTP 422) raise DeliveryError and are NOT retried.
"""

from __future__ import annotations

import base64
import logging
import os
from pathlib import Path

from .exceptions import DeliveryError

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).parent / "templates"
FROM_EMAIL = os.getenv("FROM_EMAIL", "plans@voyager.ai")
FROM_NAME = os.getenv("FROM_NAME", "Voyager AI")

_HARD_BOUNCE_CODES = {422, 550, 551, 552, 553, 554}


def is_hard_bounce(status_code: int) -> bool:
    """Return True for permanent failures that must NOT be retried."""
    return status_code in _HARD_BOUNCE_CODES


class EmailSender:
    def __init__(self) -> None:
        api_key = os.getenv("RESEND_API_KEY")
        if not api_key:
            raise EnvironmentError("RESEND_API_KEY is not set")
        import resend
        resend.api_key = api_key
        self._resend = resend

    async def send(
        self,
        to_email: str,
        destination: str,
        duration_days: int,
        itinerary: dict,
        review_pass: bool,
        score: float,
        pdf_bytes: bytes,
    ) -> None:
        html = self._render_html(destination, duration_days, itinerary, review_pass, score)
        subject = f"Your {destination} Itinerary — Voyager AI"

        pdf_b64 = base64.b64encode(pdf_bytes).decode()
        filename = f"{destination.replace(' ', '_')}_itinerary.pdf"

        try:
            import asyncio
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self._resend.Emails.send({
                    "from": f"{FROM_NAME} <{FROM_EMAIL}>",
                    "to": [to_email],
                    "subject": subject,
                    "html": html,
                    "attachments": [
                        {
                            "filename": filename,
                            "content": pdf_b64,
                            "content_type": "application/pdf",
                        }
                    ],
                }),
            )
        except Exception as exc:
            exc_str = str(exc)
            # Resend raises on 4xx/5xx — detect hard bounce (invalid recipient)
            if "422" in exc_str or "invalid_to" in exc_str.lower() or "bounced" in exc_str.lower():
                err = DeliveryError(f"Hard email bounce for {to_email}: {exc}")
                err.hard_bounce = True
                raise err
            raise  # transient — caller will retry

        logger.info("Email sent to %s (id=%s)", to_email, getattr(response, "id", "?"))

    def _render_html(
        self,
        destination: str,
        duration_days: int,
        itinerary: dict,
        review_pass: bool,
        score: float,
    ) -> str:
        try:
            from jinja2 import Environment, FileSystemLoader
            env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))
            template = env.get_template("email_html.jinja2")
            return template.render(
                destination=destination,
                duration_days=duration_days,
                itinerary=itinerary,
                review_pass=review_pass,
                score=score,
            )
        except Exception:
            return self._fallback_html(destination, duration_days, itinerary, review_pass, score)

    def _fallback_html(
        self,
        destination: str,
        duration_days: int,
        itinerary: dict,
        review_pass: bool,
        score: float,
    ) -> str:
        total = itinerary.get("trip_summary", {}).get("estimated_total", 0)
        verified = f"<p style='color:#4A6741;font-weight:bold;'>PLAN VERIFIED ✓ ({round(score)}/100)</p>" if review_pass else ""
        return f"""<!DOCTYPE html><html><body style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:20px;">
<div style="background:#000;color:#fff;padding:24px;">
  <h1 style="font-size:24px;margin:0;">Voyager AI</h1>
</div>
<div style="padding:24px;">
  <h2 style="font-size:20px;">{destination}</h2>
  <p>{duration_days}-day itinerary &mdash; Est. ${total:.0f}</p>
  {verified}
  <p>Your complete itinerary is attached as a PDF.</p>
  <hr>
  <p style="color:#666;font-size:12px;">All prices are estimates and subject to change.
  You received this because you requested delivery from Voyager AI.</p>
</div>
</body></html>"""
