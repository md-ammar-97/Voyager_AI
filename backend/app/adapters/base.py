"""
Abstract base class for all tool adapters.
Agents access tools only through this interface so providers can be swapped.
"""

from abc import ABC, abstractmethod
from typing import Literal, Optional

from pydantic import BaseModel


class SearchResult(BaseModel):
    title: str
    snippet: str
    url: str
    data_source: Literal["live", "cache", "fallback"] = "fallback"


class PlaceDetail(BaseModel):
    name: str
    city: str
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    rating: Optional[float] = None
    opening_hours: Optional[str] = None
    price_level: Optional[int] = None
    data_source: Literal["live", "cache", "fallback"] = "fallback"


class RouteResult(BaseModel):
    from_: str
    to: str
    mode: str
    duration_min: int
    distance_km: Optional[float] = None
    is_estimate: bool = True
    data_source: Literal["live", "cache", "fallback"] = "fallback"


class HotelEstimate(BaseModel):
    city: str
    area: str
    est_cost_per_night: float
    currency: str = "USD"
    is_estimate: bool = True
    confidence: Literal["high", "medium", "low"] = "medium"
    data_source: Literal["live", "cache", "fallback"] = "fallback"


class PriceRange(BaseModel):
    category: str
    city: str
    low: float
    high: float
    typical: float
    currency: str = "USD"
    is_estimate: bool = True
    data_source: Literal["live", "cache", "fallback"] = "fallback"


class ToolAdapter(ABC):
    @abstractmethod
    async def web_search(self, query: str) -> list[SearchResult]:
        """Return top search results for a query."""

    @abstractmethod
    async def places_lookup(self, name: str, city: str) -> PlaceDetail:
        """Look up a specific place by name and city."""

    @abstractmethod
    async def routing(self, origin: str, destination: str, mode: str) -> RouteResult:
        """Get routing info between two points."""

    @abstractmethod
    async def hotel_data(self, city: str, area: str, nights: int) -> HotelEstimate:
        """Get hotel cost estimates for a city/area."""

    @abstractmethod
    async def fx_rate(self, from_currency: str, to_currency: str) -> float:
        """Get the current FX rate between two currencies."""

    @abstractmethod
    async def activity_pricing(self, category: str, city: str) -> PriceRange:
        """Get price ranges for a category of activity in a city."""
