"""
FlightStatusAdapter — real-time flight status for in-trip mode.

Primary:  FlightAware AeroAPI  (Starter: 400 req/day, 4 queries/min)
Fallback: OpenSky Network      (free; checks if flight is currently airborne)

Usage:
    adapter = FlightStatusAdapter(fa_key="...", os_id="...", os_secret="...")
    status = await adapter.get_status("JL123")
"""

from __future__ import annotations

import logging
from typing import Optional

import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)

FLIGHTAWARE_BASE = "https://aeroapi.flightaware.com/aeroapi"
OPENSKY_BASE = "https://opensky-network.org/api"


class FlightStatus(BaseModel):
    flight_number: str
    origin_iata: Optional[str] = None
    destination_iata: Optional[str] = None
    scheduled_departure: Optional[str] = None   # ISO 8601
    actual_departure: Optional[str] = None
    scheduled_arrival: Optional[str] = None
    actual_arrival: Optional[str] = None
    status: str                                  # Scheduled | En Route | Landed | Delayed | Cancelled | Unknown
    delay_min: Optional[int] = None
    is_airborne: Optional[bool] = None
    data_source: str                             # "flightaware" | "opensky" | "none"


class FlightStatusAdapter:
    def __init__(
        self,
        fa_key: str = "",
        os_id: str = "",
        os_secret: str = "",
    ) -> None:
        self._fa_key = fa_key
        self._os_id = os_id
        self._os_secret = os_secret

    async def get_status(self, flight_number: str) -> FlightStatus:
        ident = flight_number.strip().upper().replace(" ", "")

        if self._fa_key:
            try:
                return await self._flightaware(ident)
            except Exception as exc:
                logger.warning("FlightAware failed for %s: %s — trying OpenSky", ident, exc)

        if self._os_id and self._os_secret:
            try:
                return await self._opensky(ident)
            except Exception as exc:
                logger.warning("OpenSky failed for %s: %s", ident, exc)

        return FlightStatus(flight_number=ident, status="Unknown", data_source="none")

    async def _flightaware(self, ident: str) -> FlightStatus:
        async with httpx.AsyncClient(timeout=12) as client:
            resp = await client.get(
                f"{FLIGHTAWARE_BASE}/flights/{ident}",
                headers={"x-apikey": self._fa_key},
                params={"max_pages": 1},
            )
            resp.raise_for_status()
            flights = resp.json().get("flights", [])

        if not flights:
            return FlightStatus(flight_number=ident, status="Unknown", data_source="flightaware")

        f = flights[0]
        delay_sec = f.get("departure_delay") or 0

        if f.get("cancelled"):
            status = "Cancelled"
        elif f.get("actual_in"):
            status = "Landed"
        elif f.get("actual_out") or f.get("actual_off"):
            status = "En Route"
        elif delay_sec > 300:
            status = "Delayed"
        else:
            status = "Scheduled"

        return FlightStatus(
            flight_number=ident,
            origin_iata=(f.get("origin") or {}).get("code_iata"),
            destination_iata=(f.get("destination") or {}).get("code_iata"),
            scheduled_departure=f.get("scheduled_out"),
            actual_departure=f.get("actual_out"),
            scheduled_arrival=f.get("scheduled_in"),
            actual_arrival=f.get("actual_in"),
            status=status,
            delay_min=int(delay_sec / 60) if delay_sec else None,
            is_airborne=bool(f.get("actual_out") and not f.get("actual_in")),
            data_source="flightaware",
        )

    async def _opensky(self, callsign: str) -> FlightStatus:
        # OpenSky callsigns are 8 chars, padded with spaces
        padded = callsign.ljust(8)
        async with httpx.AsyncClient(timeout=12) as client:
            resp = await client.get(
                f"{OPENSKY_BASE}/states/all",
                params={"callsign": padded},
                auth=(self._os_id, self._os_secret),
            )
            resp.raise_for_status()
            states = resp.json().get("states") or []

        # State vector index 8 = on_ground (bool)
        is_airborne = bool(states) and states[0][8] is False

        return FlightStatus(
            flight_number=callsign,
            is_airborne=is_airborne,
            status="En Route" if is_airborne else "Unknown",
            data_source="opensky",
        )
