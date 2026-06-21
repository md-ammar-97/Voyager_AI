"""
AffiliateService — generates tracked affiliate URLs and records click/impression events.

Supported partner codes:
  booking    → Booking.com affiliate via affiliate_id env var
  viator     → Viator / TripAdvisor Experiences affiliate
  getyourguide → GetYourGuide affiliate
  klook      → Klook affiliate
  direct     → Direct link passthrough (no commission, UTM only)
"""
from __future__ import annotations

import logging
import uuid
from typing import Optional
from urllib.parse import urlparse, urlunparse, parse_qs, urlencode


logger = logging.getLogger(__name__)

# ── Partner registry ──────────────────────────────────────────────────────────

# Maps partner code → (base_affiliate_url_template, commission_pct)
# Templates use {booking_url} as the original destination URL placeholder.
_PARTNER_REGISTRY: dict[str, dict] = {
    "booking": {
        "commission_pct": 4.0,
        "utm_source": "voyager-ai",
        "utm_medium": "travel-plan",
        "utm_campaign": "plan-booking",
    },
    "viator": {
        "commission_pct": 8.0,
        "utm_source": "voyager-ai",
        "utm_medium": "travel-plan",
        "utm_campaign": "activity-booking",
    },
    "getyourguide": {
        "commission_pct": 8.0,
        "utm_source": "voyager-ai",
        "utm_medium": "travel-plan",
        "utm_campaign": "activity-booking",
    },
    "klook": {
        "commission_pct": 6.0,
        "utm_source": "voyager-ai",
        "utm_medium": "travel-plan",
        "utm_campaign": "activity-booking",
    },
    "direct": {
        "commission_pct": 0.0,
        "utm_source": "voyager-ai",
        "utm_medium": "travel-plan",
        "utm_campaign": "direct",
    },
}

_DEFAULT_PARTNER = "direct"


def _guess_partner(url: str) -> str:
    """Infer affiliate partner from URL domain."""
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return _DEFAULT_PARTNER

    if "booking.com" in host:
        return "booking"
    if "viator.com" in host:
        return "viator"
    if "getyourguide.com" in host:
        return "getyourguide"
    if "klook.com" in host:
        return "klook"
    return "direct"


def generate_tracked_url(
    booking_url: str,
    partner: Optional[str],
    click_id: str,
    request_id: str,
) -> str:
    """
    Add UTM tracking + click_id to a booking URL.
    Does NOT redirect through a server — just appends query params.
    """
    if not booking_url:
        return booking_url

    partner = partner or _guess_partner(booking_url)
    cfg = _PARTNER_REGISTRY.get(partner, _PARTNER_REGISTRY[_DEFAULT_PARTNER])

    try:
        parsed = urlparse(booking_url)
        existing = parse_qs(parsed.query)

        params = {
            "utm_source": cfg["utm_source"],
            "utm_medium": cfg["utm_medium"],
            "utm_campaign": cfg["utm_campaign"],
            "utm_content": request_id[:8],
            "ref": f"voyager-{click_id[:8]}",
        }
        # Existing params take precedence for utm_* if already set by the operator
        for k, v in params.items():
            if k not in existing:
                existing[k] = [v]

        new_query = urlencode({k: v[0] for k, v in existing.items()})
        tracked = urlunparse(parsed._replace(query=new_query))
        return tracked
    except Exception as exc:
        logger.warning("generate_tracked_url failed: %s", exc)
        return booking_url


class AffiliateService:
    """
    Builds tracked URLs and records click/impression telemetry.
    All write operations are fire-and-forget via DB; the URL generation is synchronous.
    """

    def tracked_url(
        self,
        booking_url: str,
        partner: Optional[str] = None,
        request_id: str = "",
        click_id: Optional[str] = None,
    ) -> tuple[str, str]:
        """
        Returns (tracked_url, click_id).
        The click_id must be passed back in the booking-click event.
        """
        cid = click_id or str(uuid.uuid4())
        url = generate_tracked_url(booking_url, partner, cid, request_id)
        return url, cid

    async def record_click(
        self,
        request_id: str,
        partner: str,
        item_name: str,
        item_type: str,
        city: str,
        booking_url: str,
        click_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Write a click event to the DB. Returns the click_id."""
        from app.db import get_db_pool
        click_id = click_id or str(uuid.uuid4())
        partner = partner or _guess_partner(booking_url)
        cfg = _PARTNER_REGISTRY.get(partner, _PARTNER_REGISTRY[_DEFAULT_PARTNER])

        try:
            pool = await get_db_pool()
            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO booking_clicks
                      (id, click_id, request_id, partner, item_name, item_type,
                       city, booking_url, commission_pct, session_id)
                    VALUES ($1, $2, $3::uuid, $4, $5, $6, $7, $8, $9, $10)
                    ON CONFLICT (click_id) DO NOTHING
                    """,
                    str(uuid.uuid4()),
                    click_id,
                    request_id,
                    partner,
                    item_name,
                    item_type,
                    city,
                    booking_url,
                    cfg["commission_pct"],
                    session_id,
                )
        except Exception as exc:
            logger.error("record_click DB write failed: %s", exc)

        return click_id

    async def get_click_summary(self, request_id: str) -> dict:
        """Return click count and estimated commission for a plan."""
        from app.db import get_db_pool
        try:
            pool = await get_db_pool()
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT COUNT(*) AS total_clicks,
                           SUM(commission_pct) AS commission_sum,
                           ARRAY_AGG(DISTINCT partner) AS partners
                    FROM booking_clicks
                    WHERE request_id = $1::uuid
                    """,
                    request_id,
                )
            return {
                "total_clicks": row["total_clicks"] or 0,
                "commission_sum": float(row["commission_sum"] or 0),
                "partners": list(row["partners"] or []),
            }
        except Exception as exc:
            logger.warning("get_click_summary failed: %s", exc)
            return {"total_clicks": 0, "commission_sum": 0.0, "partners": []}
