"""
OriginFlightsAgent — Epic R18.

Given the origin city + destination + approximate travel month, returns:
- Estimated flight cost range (USD)
- Typical flight duration
- Data source (live | cache | estimate)

Uses the OTAToolAdapter's Amadeus integration when available,
falls back to a static route-cost KB.
"""

from __future__ import annotations

import logging
from typing import Optional

from app.adapters import OTAToolAdapter
from app.models.plan_state import Constraints, FlightSegment

logger = logging.getLogger(__name__)

# Static fallback: typical min economy prices by distance bucket (USD)
_DISTANCE_PRICE_MAP = {
    "short": (80, 250),    # <2,000 km
    "medium": (200, 600),  # 2,000–6,000 km
    "long": (400, 1200),   # 6,000–12,000 km
    "ultra": (700, 2500),  # >12,000 km
}

_DURATION_MAP = {
    "short": 120,
    "medium": 480,
    "long": 840,
    "ultra": 1200,
}

# Rough distance tier table by continent pairs
_ROUTE_TIERS: dict[tuple[str, str], str] = {
    ("EU", "EU"): "short", ("NA", "NA"): "short", ("AS", "AS"): "short",
    ("EU", "NA"): "long", ("NA", "EU"): "long",
    ("EU", "AS"): "long", ("AS", "EU"): "long",
    ("NA", "AS"): "ultra", ("AS", "NA"): "ultra",
    ("EU", "OC"): "ultra", ("OC", "EU"): "ultra",
    ("NA", "OC"): "ultra", ("OC", "NA"): "ultra",
    ("AS", "OC"): "medium", ("OC", "AS"): "medium",
    ("SA", "NA"): "medium", ("NA", "SA"): "medium",
    ("SA", "EU"): "long", ("EU", "SA"): "long",
}

_COUNTRY_CONTINENT = {
    "us": "NA", "ca": "NA", "mx": "NA",
    "gb": "EU", "fr": "EU", "de": "EU", "it": "EU", "es": "EU",
    "jp": "AS", "cn": "AS", "in": "AS", "kr": "AS", "th": "AS",
    "au": "OC", "nz": "OC",
    "br": "SA", "ar": "SA", "co": "SA",
    "za": "AF", "eg": "AF", "ng": "AF",
}

# Known IATA airport codes for popular cities
_CITY_IATA = {
    "tokyo": "TYO", "osaka": "KIX", "kyoto": "ITM",
    "london": "LHR", "paris": "CDG", "berlin": "BER", "rome": "FCO",
    "new york": "JFK", "los angeles": "LAX", "chicago": "ORD",
    "sydney": "SYD", "melbourne": "MEL",
    "dubai": "DXB", "singapore": "SIN", "bangkok": "BKK",
    "barcelona": "BCN", "amsterdam": "AMS", "madrid": "MAD",
    "toronto": "YYZ", "vancouver": "YVR",
    "hong kong": "HKG", "beijing": "PEK", "shanghai": "PVG",
    "delhi": "DEL", "mumbai": "BOM",
    "istanbul": "IST", "moscow": "SVO",
    "cairo": "CAI", "nairobi": "NBO",
}


class OriginFlightsAgent:
    def __init__(self) -> None:
        self._adapter = OTAToolAdapter()

    async def run(self, constraints: Constraints) -> Optional[FlightSegment]:
        origin = constraints.origin
        if not origin or not constraints.include_flights:
            return None

        origin_city = origin.city.lower()
        dest_country = _guess_country(constraints.destination)
        origin_country = (origin.country or "").lower()

        origin_iata = origin.airport_iata or _CITY_IATA.get(origin_city, origin_city[:3].upper())
        dest_cities = constraints.cities or [constraints.destination]
        dest_iata = _CITY_IATA.get(dest_cities[0].lower(), dest_cities[0][:3].upper())

        travel_month = None
        if constraints.dates and constraints.dates.start:
            travel_month = constraints.dates.start[:7]  # YYYY-MM

        # Try live Amadeus pricing
        try:
            flight = await self._fetch_live_flight(
                origin_iata, dest_iata, travel_month, origin_city,
                dest_cities[0] if dest_cities else constraints.destination
            )
            if flight:
                logger.info("Origin flights: live price %s→%s = $%s",
                            origin_iata, dest_iata, flight.est_price_usd)
                return flight
        except Exception as exc:
            logger.warning("Live flight pricing failed: %s — using estimate", exc)

        # Fallback: estimate from static table
        return self._estimate_flight(
            origin_iata, dest_iata, origin_country, dest_country,
            origin_city, dest_cities[0] if dest_cities else constraints.destination,
            travel_month,
        )

    async def _fetch_live_flight(
        self, origin_iata: str, dest_iata: str, travel_month: Optional[str],
        origin_city: str, dest_city: str,
    ) -> Optional[FlightSegment]:
        token = await self._adapter._amadeus_access_token()
        if not token or not travel_month:
            return None

        import httpx
        year, month = travel_month.split("-")
        departure_date = f"{year}-{month}-15"  # mid-month estimate

        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(
                "https://test.api.amadeus.com/v2/shopping/flight-offers",
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "originLocationCode": origin_iata,
                    "destinationLocationCode": dest_iata,
                    "departureDate": departure_date,
                    "adults": 1,
                    "nonStop": "false",
                    "max": 5,
                    "currencyCode": "USD",
                },
                timeout=10,
            )
            r.raise_for_status()
            offers = r.json().get("data", [])

        if not offers:
            return None

        prices = []
        durations = []
        for offer in offers:
            try:
                price = float(offer["price"]["total"])
                prices.append(price)
                # Parse ISO 8601 duration PT14H30M
                dur_str = offer["itineraries"][0]["duration"]
                hours = int(dur_str.split("H")[0].replace("PT", "")) if "H" in dur_str else 0
                mins = int(dur_str.split("H")[1].replace("M", "")) if "H" in dur_str and "M" in dur_str else 0
                durations.append(hours * 60 + mins)
            except (KeyError, IndexError, ValueError):
                continue

        if not prices:
            return None

        return FlightSegment(
            origin_iata=origin_iata,
            destination_iata=dest_iata,
            origin_city=origin_city,
            destination_city=dest_city,
            est_price_usd=round(min(prices), 2),
            typical_duration_min=int(sum(durations) / len(durations)) if durations else None,
            travel_month=travel_month,
            is_estimate=False,
            data_source="live",
        )

    def _estimate_flight(
        self, origin_iata: str, dest_iata: str,
        origin_country: str, dest_country: str,
        origin_city: str, dest_city: str,
        travel_month: Optional[str],
    ) -> FlightSegment:
        origin_cont = _COUNTRY_CONTINENT.get(origin_country, "NA")
        dest_cont = _COUNTRY_CONTINENT.get(dest_country, "AS")
        tier = _ROUTE_TIERS.get((origin_cont, dest_cont), "long")
        low, high = _DISTANCE_PRICE_MAP[tier]
        typical = (low + high) // 2
        dur_min = _DURATION_MAP[tier]

        return FlightSegment(
            origin_iata=origin_iata,
            destination_iata=dest_iata,
            origin_city=origin_city,
            destination_city=dest_city,
            est_price_usd=float(typical),
            typical_duration_min=dur_min,
            travel_month=travel_month,
            is_estimate=True,
            data_source="estimate",
            notes=f"Estimate based on typical {tier}-haul fares (${low}–${high}). Book early for best prices.",
        )


def _guess_country(destination: str) -> str:
    dest_lower = destination.lower()
    country_map = {
        "japan": "jp", "france": "fr", "germany": "de", "italy": "it",
        "spain": "es", "uk": "gb", "united kingdom": "gb", "england": "gb",
        "usa": "us", "united states": "us", "australia": "au",
        "thailand": "th", "india": "in", "china": "cn", "korea": "kr",
        "brazil": "br", "mexico": "mx", "canada": "ca", "singapore": "sg",
    }
    for name, code in country_map.items():
        if name in dest_lower:
            return code
    return "jp"  # safe default
