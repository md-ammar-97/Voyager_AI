"""
LiveToolAdapter — wraps real external APIs.
Falls back to FallbackToolAdapter on any error.
Content from external sources is sanitized before returning.

Routing priority:
  1. Google Maps (all modes including transit)  — when GOOGLE_MAPS_API_KEY set
  2. OpenRouteService                           — when ORS_API_KEY set (driving/walking only)
  3. FallbackToolAdapter (LLM estimates)        — always available

Places lookup priority:
  1. Google Maps Places API                     — when GOOGLE_MAPS_API_KEY set
  2. ORS geocoding (lat/lng only)               — when ORS_API_KEY set
  3. FallbackToolAdapter                        — always available
"""

import re
import logging
from typing import Optional

import httpx

from app.config import get_settings
from .base import (
    HotelEstimate,
    PlaceDetail,
    PriceRange,
    RouteResult,
    SearchResult,
    ToolAdapter,
)
from .fallback import FallbackToolAdapter

logger = logging.getLogger(__name__)

_INJECTION_PATTERNS = re.compile(
    r"(ignore (previous|all) instructions?|system prompt|you are now|"
    r"act as|disregard|override|<\|.*?\|>)",
    re.IGNORECASE,
)


def _sanitize(text: str) -> str:
    """Strip instruction-like patterns from external content."""
    return _INJECTION_PATTERNS.sub("[content removed]", text)


# ORS profile for each routing mode
_ORS_PROFILES = {
    "driving": "driving-car",
    "drive": "driving-car",
    "car": "driving-car",
    "walk": "foot-walking",
    "walking": "foot-walking",
    "foot": "foot-walking",
    "bike": "cycling-regular",
    "cycling": "cycling-regular",
}
# Modes that need transit routing — ORS cannot handle these
_TRANSIT_MODES = {"shinkansen", "train", "bus", "transit", "subway", "metro", "ferry"}


class LiveToolAdapter(ToolAdapter):
    def __init__(self):
        self.settings = get_settings()
        self._fallback = FallbackToolAdapter()
        self._client = httpx.AsyncClient(timeout=10.0)

    # ── ORS helpers ───────────────────────────────────────────────────────────

    async def _ors_geocode(self, place: str) -> Optional[tuple[float, float]]:
        """Returns (lat, lon) using ORS Pelias geocoding. None on failure."""
        if not self.settings.ors_api_key:
            return None
        try:
            resp = await self._client.get(
                f"{self.settings.ors_base_url}/geocode/search",
                params={"api_key": self.settings.ors_api_key, "text": place, "size": 1},
                timeout=8,
            )
            resp.raise_for_status()
            features = resp.json().get("features", [])
            if not features:
                return None
            coords = features[0]["geometry"]["coordinates"]  # ORS returns [lon, lat]
            return float(coords[1]), float(coords[0])  # return (lat, lon)
        except Exception as exc:
            logger.warning("ORS geocode failed for '%s': %s", place, exc)
            return None

    async def _ors_routing(self, origin: str, destination: str, mode: str) -> Optional[RouteResult]:
        """Call ORS Directions API. Returns None if geocoding fails."""
        profile = _ORS_PROFILES.get(mode.lower(), "driving-car")
        origin_coords = await self._ors_geocode(origin)
        dest_coords = await self._ors_geocode(destination)
        if not origin_coords or not dest_coords:
            return None
        try:
            # ORS expects [lon, lat] in coordinates array
            resp = await self._client.post(
                f"{self.settings.ors_base_url}/v2/directions/{profile}",
                headers={
                    "Authorization": self.settings.ors_api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "coordinates": [
                        [origin_coords[1], origin_coords[0]],
                        [dest_coords[1], dest_coords[0]],
                    ]
                },
                timeout=10,
            )
            resp.raise_for_status()
            routes = resp.json().get("routes", [])
            if not routes:
                return None
            summary = routes[0]["summary"]
            return RouteResult(
                from_=origin,
                to=destination,
                mode=mode,
                duration_min=int(summary["duration"] / 60),
                distance_km=round(summary["distance"] / 1000, 1),
                is_estimate=False,
                data_source="live",
            )
        except Exception as exc:
            logger.warning("ORS routing failed %s→%s: %s", origin, destination, exc)
            return None

    # ── ToolAdapter interface ─────────────────────────────────────────────────

    async def web_search(self, query: str) -> list[SearchResult]:
        if not self.settings.serper_api_key:
            return await self._fallback.web_search(query)
        try:
            resp = await self._client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": self.settings.serper_api_key},
                json={"q": query, "num": 5},
                timeout=8,
            )
            resp.raise_for_status()
            data = resp.json()
            results = []
            for item in data.get("organic", []):
                results.append(SearchResult(
                    title=_sanitize(item.get("title", "")),
                    snippet=_sanitize(item.get("snippet", "")),
                    url=item.get("link", ""),
                    data_source="live",
                ))
            return results or await self._fallback.web_search(query)
        except Exception as exc:
            logger.warning("web_search failed: %s — falling back", exc)
            return await self._fallback.web_search(query)

    async def places_lookup(self, name: str, city: str) -> PlaceDetail:
        # 1. Google Maps Places (full detail: rating, hours, price level)
        if self.settings.google_maps_api_key:
            try:
                resp = await self._client.get(
                    "https://maps.googleapis.com/maps/api/place/findplacefromtext/json",
                    params={
                        "input": f"{name} {city}",
                        "inputtype": "textquery",
                        "fields": "name,geometry,rating,opening_hours,price_level,formatted_address",
                        "key": self.settings.google_maps_api_key,
                    },
                    timeout=8,
                )
                resp.raise_for_status()
                candidates = resp.json().get("candidates", [])
                if candidates:
                    c = candidates[0]
                    geo = c.get("geometry", {}).get("location", {})
                    return PlaceDetail(
                        name=_sanitize(c.get("name", name)),
                        city=city,
                        address=_sanitize(c.get("formatted_address", "")),
                        lat=geo.get("lat"),
                        lng=geo.get("lng"),
                        rating=c.get("rating"),
                        opening_hours=str(c.get("opening_hours", {}).get("weekday_text", "")),
                        price_level=c.get("price_level"),
                        data_source="live",
                    )
            except Exception as exc:
                logger.warning("places_lookup (Google) failed: %s — trying ORS", exc)

        # 2. ORS geocoding (lat/lng only; no ratings/hours)
        if self.settings.ors_api_key:
            coords = await self._ors_geocode(f"{name}, {city}")
            if coords:
                lat, lon = coords
                return PlaceDetail(name=name, city=city, lat=lat, lng=lon, data_source="live")

        return await self._fallback.places_lookup(name, city)

    async def routing(self, origin: str, destination: str, mode: str) -> RouteResult:
        # 1. Google Maps (handles transit, shinkansen, etc.)
        if self.settings.google_maps_api_key:
            try:
                resp = await self._client.get(
                    "https://maps.googleapis.com/maps/api/directions/json",
                    params={
                        "origin": origin,
                        "destination": destination,
                        "mode": "transit" if mode in _TRANSIT_MODES else "driving",
                        "key": self.settings.google_maps_api_key,
                    },
                    timeout=8,
                )
                resp.raise_for_status()
                routes = resp.json().get("routes", [])
                if routes:
                    leg = routes[0]["legs"][0]
                    return RouteResult(
                        from_=origin,
                        to=destination,
                        mode=mode,
                        duration_min=leg["duration"]["value"] // 60,
                        distance_km=round(leg["distance"]["value"] / 1000, 1),
                        is_estimate=False,
                        data_source="live",
                    )
            except Exception as exc:
                logger.warning("routing (Google) failed: %s — trying ORS/fallback", exc)

        # 2. ORS for driving/walking only (no transit support)
        if self.settings.ors_api_key and mode.lower() not in _TRANSIT_MODES:
            result = await self._ors_routing(origin, destination, mode)
            if result:
                return result

        return await self._fallback.routing(origin, destination, mode)

    async def hotel_data(self, city: str, area: str, nights: int) -> HotelEstimate:
        result = await self._fallback.hotel_data(city, area, nights)
        return result

    async def fx_rate(self, from_currency: str, to_currency: str) -> float:
        if from_currency.upper() == to_currency.upper():
            return 1.0
        try:
            if self.settings.fx_api_key:
                resp = await self._client.get(
                    f"https://api.exchangerate-api.com/v4/latest/{from_currency.upper()}",
                    timeout=5,
                )
                resp.raise_for_status()
                return resp.json()["rates"].get(to_currency.upper(), 1.0)
        except Exception as exc:
            logger.warning("fx_rate failed: %s — falling back", exc)
        return await self._fallback.fx_rate(from_currency, to_currency)

    async def activity_pricing(self, category: str, city: str) -> PriceRange:
        return await self._fallback.activity_pricing(category, city)
