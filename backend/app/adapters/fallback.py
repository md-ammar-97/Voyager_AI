"""
FallbackToolAdapter — static lookup tables used when live APIs are unavailable.
All results are labeled data_source='fallback' and is_estimate=True.
"""

from .base import (
    HotelEstimate,
    PlaceDetail,
    PriceRange,
    RouteResult,
    SearchResult,
    ToolAdapter,
)

# Rough nightly hotel cost bands by destination tier (USD)
_HOTEL_BANDS: dict[str, float] = {
    "tokyo": 130,
    "kyoto": 110,
    "osaka": 100,
    "paris": 160,
    "london": 180,
    "new york": 200,
    "bangkok": 60,
    "bali": 50,
    "rome": 140,
    "barcelona": 130,
}

# Rough transport durations (minutes) between common city pairs
_ROUTES: dict[tuple[str, str], int] = {
    ("tokyo", "kyoto"): 140,
    ("tokyo", "osaka"): 155,
    ("kyoto", "osaka"): 15,
    ("paris", "london"): 135,
    ("paris", "amsterdam"): 180,
}

_ACTIVITY_BANDS: dict[str, tuple[float, float, float]] = {
    "temple": (0, 8, 3),
    "shrine": (0, 5, 2),
    "museum": (5, 30, 15),
    "food": (8, 50, 20),
    "restaurant": (8, 60, 25),
    "experience": (10, 80, 35),
    "park": (0, 10, 3),
    "transport": (1, 20, 5),
}


class FallbackToolAdapter(ToolAdapter):
    async def web_search(self, query: str) -> list[SearchResult]:
        return [
            SearchResult(
                title=f"[Static KB] Information about {query}",
                snippet=(
                    "This result comes from the static destination knowledge base. "
                    "Live search is unavailable. Treat as general reference only."
                ),
                url="internal://kb",
                data_source="fallback",
            )
        ]

    async def places_lookup(self, name: str, city: str) -> PlaceDetail:
        return PlaceDetail(name=name, city=city, data_source="fallback")

    async def routing(self, origin: str, destination: str, mode: str) -> RouteResult:
        key = (origin.lower(), destination.lower())
        rev = (destination.lower(), origin.lower())
        duration = _ROUTES.get(key) or _ROUTES.get(rev) or 120
        return RouteResult(
            from_=origin,
            to=destination,
            mode=mode,
            duration_min=duration,
            is_estimate=True,
            data_source="fallback",
        )

    async def hotel_data(self, city: str, area: str, nights: int) -> HotelEstimate:
        rate = _HOTEL_BANDS.get(city.lower(), 100)
        return HotelEstimate(
            city=city,
            area=area,
            est_cost_per_night=rate,
            currency="USD",
            is_estimate=True,
            confidence="low",
            data_source="fallback",
        )

    async def fx_rate(self, from_currency: str, to_currency: str) -> float:
        if from_currency.upper() == to_currency.upper():
            return 1.0
        # Return 1.0 with a note that this is a stub — always treat as estimate
        return 1.0

    async def activity_pricing(self, category: str, city: str) -> PriceRange:
        cat = category.lower()
        for k, (low, high, typical) in _ACTIVITY_BANDS.items():
            if k in cat:
                return PriceRange(category=category, city=city, low=low, high=high, typical=typical, currency="USD", data_source="fallback")
        return PriceRange(category=category, city=city, low=5, high=60, typical=25, currency="USD", data_source="fallback")
