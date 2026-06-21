"""
MockToolAdapter — hardcoded realistic responses for the canonical Japan/Tokyo+Kyoto case.
Used during development and in the eval set to remove live-API dependencies.
"""

from .base import (
    HotelEstimate,
    PlaceDetail,
    PriceRange,
    RouteResult,
    SearchResult,
    ToolAdapter,
)


class MockToolAdapter(ToolAdapter):
    async def web_search(self, query: str) -> list[SearchResult]:
        q = query.lower()
        if "kyoto" in q and "temple" in q:
            return [
                SearchResult(
                    title="Fushimi Inari-taisha, Kyoto — Early Morning Visit Guide",
                    snippet="Thousands of vermillion torii gates line the mountain path. Arrive before 7am to avoid crowds on weekdays.",
                    url="https://example-travel.com/fushimi-inari",
                    data_source="fallback",
                ),
                SearchResult(
                    title="Kinkaku-ji (Golden Pavilion) — Crowd Tips",
                    snippet="Best visited on weekday mornings. Opens at 9am. Budget ~600 yen admission.",
                    url="https://example-travel.com/kinkakuji",
                    data_source="fallback",
                ),
                SearchResult(
                    title="Arashiyama Bamboo Grove — Quiet Hours",
                    snippet="Arrive at 6-7am for an uncrowded experience. Combine with Tenryu-ji garden.",
                    url="https://example-travel.com/arashiyama",
                    data_source="fallback",
                ),
            ]
        if "tokyo" in q and "food" in q:
            return [
                SearchResult(
                    title="Tsukiji Outer Market — Best Food Stalls",
                    snippet="Tuna sushi, tamagoyaki, fresh oysters. Arrive by 8am before the rush. Market never truly closes.",
                    url="https://example-travel.com/tsukiji",
                    data_source="fallback",
                ),
                SearchResult(
                    title="Yanaka Ginza — Low-Crowd Tokyo Food Street",
                    snippet="Old-Tokyo shopping street with affordable local food. Very few tourists vs. Harajuku or Shibuya.",
                    url="https://example-travel.com/yanaka",
                    data_source="fallback",
                ),
                SearchResult(
                    title="Depachika (Department Store Basements) — Tokyo Food",
                    snippet="Isetan in Shinjuku or Takashimaya in Nihonbashi. International and Japanese gourmet food halls. Not a tourist trap.",
                    url="https://example-travel.com/depachika",
                    data_source="fallback",
                ),
            ]
        # Generic fallback results
        return [
            SearchResult(
                title=f"Travel Guide: {query}",
                snippet="Comprehensive information about this destination, attractions, and local tips.",
                url="https://example-travel.com/generic",
                data_source="fallback",
            )
        ]

    async def places_lookup(self, name: str, city: str) -> PlaceDetail:
        places = {
            "fushimi inari": PlaceDetail(name="Fushimi Inari-taisha", city="Kyoto", lat=34.967, lng=135.773, rating=4.7, opening_hours="Open 24h", price_level=0, data_source="fallback"),
            "kinkaku-ji": PlaceDetail(name="Kinkaku-ji", city="Kyoto", lat=35.039, lng=135.729, rating=4.6, opening_hours="9:00–17:00", price_level=1, data_source="fallback"),
            "arashiyama": PlaceDetail(name="Arashiyama Bamboo Grove", city="Kyoto", lat=35.017, lng=135.672, rating=4.5, opening_hours="Open 24h", price_level=0, data_source="fallback"),
            "tsukiji": PlaceDetail(name="Tsukiji Outer Market", city="Tokyo", lat=35.665, lng=139.770, rating=4.3, opening_hours="5:00–14:00", price_level=2, data_source="fallback"),
            "senso-ji": PlaceDetail(name="Senso-ji Temple", city="Tokyo", lat=35.714, lng=139.796, rating=4.5, opening_hours="Open 24h (main hall 6:00–17:00)", price_level=0, data_source="fallback"),
        }
        key = name.lower()
        for k, v in places.items():
            if k in key or key in k:
                return v
        return PlaceDetail(name=name, city=city, data_source="fallback")

    async def routing(self, origin: str, destination: str, mode: str) -> RouteResult:
        routes = {
            ("tokyo", "kyoto", "shinkansen"): RouteResult(from_="Tokyo", to="Kyoto", mode="shinkansen", duration_min=140, distance_km=454, is_estimate=False, data_source="fallback"),
            ("tokyo", "kyoto", "train"): RouteResult(from_="Tokyo", to="Kyoto", mode="train", duration_min=140, distance_km=454, is_estimate=False, data_source="fallback"),
            ("kyoto", "tokyo", "shinkansen"): RouteResult(from_="Kyoto", to="Tokyo", mode="shinkansen", duration_min=140, distance_km=454, is_estimate=False, data_source="fallback"),
        }
        key = (origin.lower(), destination.lower(), mode.lower())
        if key in routes:
            return routes[key]
        # Heuristic estimate
        duration = 60
        return RouteResult(from_=origin, to=destination, mode=mode, duration_min=duration, is_estimate=True, data_source="fallback")

    async def hotel_data(self, city: str, area: str, nights: int) -> HotelEstimate:
        estimates = {
            ("tokyo", "asakusa"): HotelEstimate(city="Tokyo", area="Asakusa", est_cost_per_night=120, currency="USD", confidence="medium", data_source="fallback"),
            ("tokyo", "shinjuku"): HotelEstimate(city="Tokyo", area="Shinjuku", est_cost_per_night=150, currency="USD", confidence="medium", data_source="fallback"),
            ("kyoto", "gion"): HotelEstimate(city="Kyoto", area="Gion", est_cost_per_night=130, currency="USD", confidence="medium", data_source="fallback"),
            ("kyoto", "downtown"): HotelEstimate(city="Kyoto", area="Downtown", est_cost_per_night=110, currency="USD", confidence="medium", data_source="fallback"),
        }
        key = (city.lower(), area.lower())
        if key in estimates:
            return estimates[key]
        return HotelEstimate(city=city, area=area, est_cost_per_night=100, currency="USD", confidence="low", data_source="fallback")

    async def fx_rate(self, from_currency: str, to_currency: str) -> float:
        rates = {("USD", "JPY"): 149.5, ("EUR", "USD"): 1.08, ("GBP", "USD"): 1.27}
        key = (from_currency.upper(), to_currency.upper())
        if key in rates:
            return rates[key]
        if from_currency == to_currency:
            return 1.0
        return 1.0  # Fallback identity rate

    async def activity_pricing(self, category: str, city: str) -> PriceRange:
        cat = category.lower()
        c = city.lower()
        if "temple" in cat or "shrine" in cat:
            return PriceRange(category=category, city=city, low=0, high=10, typical=4, currency="USD", data_source="fallback")
        if "food" in cat or "restaurant" in cat:
            return PriceRange(category=category, city=city, low=8, high=40, typical=18, currency="USD", data_source="fallback")
        if "transport" in cat:
            if "tokyo" in c:
                return PriceRange(category=category, city=city, low=1, high=8, typical=3, currency="USD", data_source="fallback")
            return PriceRange(category=category, city=city, low=2, high=20, typical=8, currency="USD", data_source="fallback")
        return PriceRange(category=category, city=city, low=5, high=50, typical=20, currency="USD", data_source="fallback")
