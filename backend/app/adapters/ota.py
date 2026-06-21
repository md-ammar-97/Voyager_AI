"""
OTAToolAdapter — Epic R15: Live Pricing.

Wraps a real OTA/hotel aggregator API with:
- DB-backed cache (price_snapshots table, configurable TTL)
- Graceful fallback to FallbackToolAdapter on any live call failure
- `data_source` field distinguishes live / cache / fallback on every response
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone, timedelta
from typing import Optional

import httpx

from .base import (
    ToolAdapter,
    SearchResult,
    PlaceDetail,
    RouteResult,
    HotelEstimate,
    PriceRange,
)
from .fallback import FallbackToolAdapter
from .live import LiveToolAdapter

logger = logging.getLogger(__name__)

# TTLs
HOTEL_TTL_H = int(os.getenv("OTA_HOTEL_TTL_HOURS", "48"))
FX_TTL_H = int(os.getenv("OTA_FX_TTL_HOURS", "24"))
ROUTING_TTL_H = int(os.getenv("OTA_ROUTING_TTL_HOURS", "168"))  # 7 days
ACTIVITY_TTL_H = int(os.getenv("OTA_ACTIVITY_TTL_HOURS", "168"))

# Supported OTA providers: "amadeus" | "travelport" | "mock"
OTA_PROVIDER = os.getenv("OTA_PROVIDER", "mock")
# Accept both the legacy AMADEUS_API_KEY env var and the Settings field names
AMADEUS_KEY = os.getenv("AMADEUS_CLIENT_ID") or os.getenv("AMADEUS_API_KEY", "")
AMADEUS_SECRET = os.getenv("AMADEUS_CLIENT_SECRET") or os.getenv("AMADEUS_API_SECRET", "")


def _snapshot_key(snapshot_type: str, *parts: str) -> str:
    return f"{snapshot_type}:" + ":".join(str(p).lower().replace(" ", "_") for p in parts)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


class OTAToolAdapter(ToolAdapter):
    """
    Live pricing adapter with DB cache layer.
    Falls back to LiveToolAdapter (which itself falls back to FallbackToolAdapter).
    """

    def __init__(self) -> None:
        self._fallback = FallbackToolAdapter()
        self._live = LiveToolAdapter()
        self._amadeus_token: Optional[str] = None
        self._token_expires: float = 0.0

    # ── Cache helpers ─────────────────────────────────────────────────────────

    async def _get_cached(self, key: str) -> Optional[dict]:
        try:
            from app.db import get_db_pool
            pool = await get_db_pool()
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT data FROM price_snapshots WHERE snapshot_key=$1 AND expires_at > now()",
                    key,
                )
                return dict(row["data"]) if row else None
        except Exception as exc:
            logger.debug("Cache read failed for %s: %s", key, exc)
            return None

    async def _set_cached(self, key: str, snapshot_type: str, data: dict, ttl_hours: int) -> None:
        try:
            from app.db import get_db_pool
            pool = await get_db_pool()
            expires = _now() + timedelta(hours=ttl_hours)
            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO price_snapshots (snapshot_key, snapshot_type, data, source, expires_at)
                    VALUES ($1, $2, $3, 'live', $4)
                    ON CONFLICT (snapshot_key)
                    DO UPDATE SET data=$3, source='live', fetched_at=now(), expires_at=$4
                    """,
                    key, snapshot_type, json.dumps(data), expires,
                )
        except Exception as exc:
            logger.debug("Cache write failed for %s: %s", key, exc)

    # ── Amadeus auth ──────────────────────────────────────────────────────────

    async def _amadeus_access_token(self) -> Optional[str]:
        if not AMADEUS_KEY or not AMADEUS_SECRET:
            return None
        if self._amadeus_token and time.time() < self._token_expires:
            return self._amadeus_token
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.post(
                    "https://test.api.amadeus.com/v1/security/oauth2/token",
                    data={
                        "grant_type": "client_credentials",
                        "client_id": AMADEUS_KEY,
                        "client_secret": AMADEUS_SECRET,
                    },
                )
                r.raise_for_status()
                token_data = r.json()
                self._amadeus_token = token_data["access_token"]
                self._token_expires = time.time() + token_data.get("expires_in", 1799) - 60
                return self._amadeus_token
        except Exception as exc:
            logger.warning("Amadeus auth failed: %s", exc)
            return None

    # ── hotel_data ─────────────────────────────────────────────────────────────

    async def hotel_data(self, city: str, area: str, nights: int) -> HotelEstimate:
        key = _snapshot_key("hotel_data", city, area)

        # Check cache first
        cached = await self._get_cached(key)
        if cached:
            return HotelEstimate(**{**cached, "data_source": "cache"})

        # Try live OTA
        try:
            estimate = await self._fetch_live_hotel(city, area, nights)
            await self._set_cached(key, "hotel_data", estimate.model_dump(), HOTEL_TTL_H)
            return estimate
        except Exception as exc:
            logger.warning("OTA hotel_data failed for %s/%s: %s — using fallback", city, area, exc)
            result = await self._fallback.hotel_data(city, area, nights)
            return HotelEstimate(**{**result.model_dump(), "data_source": "fallback"})

    async def _fetch_live_hotel(self, city: str, area: str, nights: int) -> HotelEstimate:
        token = await self._amadeus_access_token()
        if not token:
            # No Amadeus credentials — try the live adapter (Serper-based) as fallback
            return await self._live.hotel_data(city, area, nights)

        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(
                "https://test.api.amadeus.com/v2/shopping/hotel-offers",
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "cityCode": city[:3].upper(),
                    "adults": 1,
                    "roomQuantity": 1,
                    "currency": "USD",
                    "bestRateOnly": "true",
                    "view": "LIGHT",
                },
                timeout=10,
            )
            r.raise_for_status()
            offers = r.json().get("data", [])

        if not offers:
            raise ValueError("No hotel offers returned by Amadeus")

        prices = []
        for offer in offers[:20]:
            try:
                price = float(offer["offers"][0]["price"]["total"])
                per_night = price / max(nights, 1)
                prices.append(per_night)
            except (KeyError, TypeError, ValueError):
                continue

        if not prices:
            raise ValueError("Could not parse Amadeus prices")

        avg = sum(prices) / len(prices)
        return HotelEstimate(
            city=city,
            area=area,
            est_cost_per_night=round(avg, 2),
            currency="USD",
            is_estimate=False,
            confidence="high",
            data_source="live",
        )

    # ── fx_rate ────────────────────────────────────────────────────────────────

    async def fx_rate(self, from_currency: str, to_currency: str) -> float:
        if from_currency == to_currency:
            return 1.0

        key = _snapshot_key("fx_rate", from_currency, to_currency)
        cached = await self._get_cached(key)
        if cached:
            return float(cached.get("rate", 1.0))

        try:
            rate = await self._fetch_live_fx(from_currency, to_currency)
            await self._set_cached(key, "fx_rate", {"rate": rate}, FX_TTL_H)
            return rate
        except Exception as exc:
            logger.warning("Live FX rate failed %s→%s: %s — using fallback", from_currency, to_currency, exc)
            return await self._fallback.fx_rate(from_currency, to_currency)

    async def _fetch_live_fx(self, from_currency: str, to_currency: str) -> float:
        fx_key = os.getenv("OPEN_EXCHANGE_RATES_APP_ID", "")
        if fx_key:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(
                    f"https://openexchangerates.org/api/latest.json?app_id={fx_key}&symbols={to_currency}&base={from_currency}"
                )
                r.raise_for_status()
                data = r.json()
                return float(data["rates"][to_currency])

        # Free fallback: exchangerate.host
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(
                f"https://api.exchangerate.host/convert?from={from_currency}&to={to_currency}&amount=1"
            )
            r.raise_for_status()
            return float(r.json()["result"])

    # ── Delegated methods (no live OTA for these in Phase 2) ─────────────────

    async def web_search(self, query: str) -> list[SearchResult]:
        return await self._live.web_search(query)

    async def places_lookup(self, name: str, city: str) -> PlaceDetail:
        return await self._live.places_lookup(name, city)

    async def routing(self, origin: str, destination: str, mode: str) -> RouteResult:
        key = _snapshot_key("routing", origin, destination, mode)
        cached = await self._get_cached(key)
        if cached:
            return RouteResult(**{**cached, "data_source": "cache"})
        result = await self._live.routing(origin, destination, mode)
        if result.data_source == "live":
            await self._set_cached(key, "routing", result.model_dump(), ROUTING_TTL_H)
        return result

    async def activity_pricing(self, category: str, city: str) -> PriceRange:
        key = _snapshot_key("activity_pricing", category, city)
        cached = await self._get_cached(key)
        if cached:
            return PriceRange(**{**cached, "data_source": "cache"})
        result = await self._live.activity_pricing(category, city)
        await self._set_cached(key, "activity_pricing", result.model_dump(), ACTIVITY_TTL_H)
        return result


# ── Price staleness checker ───────────────────────────────────────────────────

async def check_price_staleness(request_id: str, itinerary: dict, threshold_pct: float = 15.0) -> list[dict]:
    """
    Compare current live hotel prices against the prices in a saved itinerary.
    Returns a list of price_alert dicts for items that have drifted > threshold_pct.
    """
    adapter = OTAToolAdapter()
    alerts = []

    for day in itinerary.get("days", []):
        for block in day.get("blocks", []):
            if block.get("item_type") not in ("accommodation", "hotel"):
                continue
            city = block.get("city", "")
            area = block.get("area", "")
            orig_cost = block.get("est_cost")
            if not city or orig_cost is None:
                continue
            try:
                current = await adapter.hotel_data(city, area, 1)
                delta_pct = abs(current.est_cost_per_night - orig_cost) / max(orig_cost, 1) * 100
                if delta_pct > threshold_pct:
                    alerts.append({
                        "category": "stay",
                        "item_name": block.get("title", city),
                        "original_amount": orig_cost,
                        "current_amount": current.est_cost_per_night,
                        "delta_pct": round(delta_pct, 1),
                        "currency": current.currency,
                    })
            except Exception:
                pass

    return alerts
