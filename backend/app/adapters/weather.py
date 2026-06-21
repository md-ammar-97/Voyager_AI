"""
WeatherAdapter — wraps Open-Meteo (free, no API key required).
Geocoding via Open-Meteo's companion geocoding API (also free, no key).

Usage:
    forecast = await WeatherAdapter().get_forecast("Kyoto", days=5)
    # forecast.days[0].temp_max_c, .description, .precip_prob_pct
"""

from __future__ import annotations

import logging
from typing import Optional

import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)

_WMO_DESCRIPTIONS: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Icy fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Heavy drizzle",
    61: "Light rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Light snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Rain showers",
    81: "Moderate showers",
    82: "Heavy showers",
    85: "Snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm + hail",
    99: "Heavy thunderstorm + hail",
}


class DayWeather(BaseModel):
    date: str               # YYYY-MM-DD
    temp_max_c: float
    temp_min_c: float
    description: str        # human-readable from WMO code
    wmo_code: int
    precip_prob_pct: int    # 0–100


class WeatherForecast(BaseModel):
    city: str
    lat: float
    lon: float
    days: list[DayWeather]
    data_source: str = "open-meteo"


class WeatherAdapter:
    async def get_forecast(self, city: str, days: int = 5) -> Optional[WeatherForecast]:
        try:
            coords = await self._geocode(city)
            if not coords:
                logger.warning("WeatherAdapter: could not geocode '%s'", city)
                return None
            lat, lon = coords
            return await self._fetch_forecast(city, lat, lon, min(days, 14))
        except Exception as exc:
            logger.warning("WeatherAdapter.get_forecast failed for '%s': %s", city, exc)
            return None

    async def _geocode(self, city: str) -> Optional[tuple[float, float]]:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "en", "format": "json"},
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
            if not results:
                return None
            r = results[0]
            return float(r["latitude"]), float(r["longitude"])

    async def _fetch_forecast(self, city: str, lat: float, lon: float, days: int) -> WeatherForecast:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "daily": ",".join([
                        "temperature_2m_max",
                        "temperature_2m_min",
                        "weathercode",
                        "precipitation_probability_max",
                    ]),
                    "timezone": "auto",
                    "forecast_days": days,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        daily = data["daily"]
        day_list = []
        for i, date in enumerate(daily["time"][:days]):
            code = daily["weathercode"][i] or 0
            precip = daily["precipitation_probability_max"][i]
            day_list.append(DayWeather(
                date=date,
                temp_max_c=round(float(daily["temperature_2m_max"][i]), 1),
                temp_min_c=round(float(daily["temperature_2m_min"][i]), 1),
                description=_WMO_DESCRIPTIONS.get(code, "Variable"),
                wmo_code=code,
                precip_prob_pct=int(precip) if precip is not None else 0,
            ))

        return WeatherForecast(city=city, lat=lat, lon=lon, days=day_list)
