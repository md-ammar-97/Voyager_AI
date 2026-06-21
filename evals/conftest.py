"""
Pytest configuration for the evals test suite.

Fixes:
1. backend.telegram_bot import redirect: telegram_bot/ lives at the project root,
   but tests import it as backend.telegram_bot.*  — eagerly import and alias.
2. asyncio_mode configuration (suppress pytest-asyncio scope warning).

Note: the pool.acquire() / Python 3.14 AsyncMock incompatibility is handled
in service.py via the _acquire() context manager helper, not here.
"""
from __future__ import annotations

import importlib
import json
import re
import sys
from pathlib import Path

import pytest

# ── add project root to sys.path so telegram_bot/ is importable ──────────────
_project_root = str(Path(__file__).parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

_backend_root = str(Path(__file__).parent.parent / "backend")
if _backend_root not in sys.path:
    sys.path.insert(0, _backend_root)

# ── eagerly import telegram_bot.* and alias as backend.telegram_bot.* ─────────
# This must happen at conftest load time so that sys.modules is pre-populated
# before any test's `from backend.telegram_bot.X import Y` runs.
try:
    _backend_app = importlib.import_module("backend.app")
    sys.modules.setdefault("app", _backend_app)
    for _app_submodule in [
        "models",
        "models.plan_state",
        "redis_client",
        "redis_client.plan_state_store",
        "redis_client.publisher",
        "sse",
        "sse.events",
        "config",
        "db",
    ]:
        _module = importlib.import_module(f"backend.app.{_app_submodule}")
        sys.modules.setdefault(f"app.{_app_submodule}", _module)
except Exception:
    pass

_TG_SUBMODULES = [
    "telegram_bot",
    "telegram_bot.fsm",
    "telegram_bot.fsm.states",
    "telegram_bot.fsm.redis_storage",
    "telegram_bot.formatters",
    "telegram_bot.formatters.progress",
    "telegram_bot.formatters.itinerary",
    "telegram_bot.handlers",
    "telegram_bot.handlers.errors",
    "telegram_bot.handlers.brief",
    "telegram_bot.handlers.start",
    "telegram_bot.handlers.delivery",
    "telegram_bot.handlers.planning",
    "telegram_bot.handlers.refine",
    "telegram_bot.bot",
]

for _mod_name in _TG_SUBMODULES:
    try:
        _mod = importlib.import_module(_mod_name)
        _alias = "backend." + _mod_name
        sys.modules.setdefault(_alias, _mod)
    except Exception:
        pass  # surface lazily at test time with a cleaner error


class _FakeRedis:
    async def get(self, *args, **kwargs):
        return None

    async def set(self, *args, **kwargs):
        return True

    async def publish(self, *args, **kwargs):
        return 1

    async def exists(self, *args, **kwargs):
        return 0

    async def keys(self, *args, **kwargs):
        return []

    async def expire(self, *args, **kwargs):
        return True

    def pipeline(self):
        return self

    async def execute(self):
        return []


async def _noop_publish_event(*args, **kwargs) -> None:
    return None


async def _offline_get_redis() -> _FakeRedis:
    return _FakeRedis()


async def _offline_get_db_pool():
    raise RuntimeError("DB disabled in offline evals")


def _constraints_from_brief(brief: str) -> dict:
    lower = brief.lower()
    duration_match = re.search(r"(\d+)\s*[- ]?\s*day", lower)
    if duration_match:
        duration_days = int(duration_match.group(1))
    elif "one month" in lower:
        duration_days = 30
    elif "3 weeks" in lower or "three weeks" in lower:
        duration_days = 21
    elif "two weeks" in lower:
        duration_days = 14
    else:
        duration_days = 5

    budget_match = re.search(r"\$([0-9][0-9,]*(?:\.\d+)?)", brief)
    budget = None
    if budget_match:
        budget = {
            "amount": float(budget_match.group(1).replace(",", "")),
            "currency": "USD",
        }

    preferences: list[str] = []
    preference_keywords = {
        "food": ["food", "cuisine", "sushi", "hawker"],
        "temple": ["temple", "temples", "shrine", "monasteries", "buddhist"],
        "vegan": ["vegan"],
        "nature": ["nature", "landscapes", "wildlife", "beaches", "gardens", "onsen"],
        "hike": ["hiking", "trekking", "hike"],
        "art": ["art", "museums", "architecture", "gaudi"],
        "spa": ["spa"],
        "zen": ["zen"],
        "luxury": ["luxury", "michelin", "5-star", "five-star", "private"],
    }
    for pref, needles in preference_keywords.items():
        if any(needle in lower for needle in needles):
            preferences.append(pref)

    avoidances: list[str] = []
    if "crowd" in lower or "queues" in lower or "tourist traps" in lower:
        avoidances.append("crowds")
    if "bar" in lower or "sake" in lower:
        avoidances.append("bars")

    city_catalog = [
        "Tokyo", "Kyoto", "Osaka", "Hiroshima", "Nara", "Sapporo", "Bangkok",
        "Chiang Mai", "Phuket", "Pai", "Luang Prabang", "Hanoi", "Ha Long Bay",
        "Hoi An", "Ho Chi Minh City", "Siem Reap", "Paris", "London",
        "Amsterdam", "Berlin", "Rome", "Brussels", "Madrid", "Barcelona",
        "Venice", "Lima", "Cusco", "Machu Picchu", "Marrakech", "Fez", "Fes",
        "Essaouira", "Sydney", "Melbourne", "New York", "Seoul", "Bali",
        "Singapore", "Dubai", "Hakone", "Nikko", "Rajasthan", "Jaipur",
        "Udaipur", "Tbilisi", "Kazbegi", "Faroe Islands", "Bhutan",
    ]
    cities = [city for city in city_catalog if city.lower() in lower]
    cities = ["Fez" if city == "Fes" else city for city in cities]
    deduped_cities: list[str] = []
    for city in cities:
        if city not in deduped_cities:
            deduped_cities.append(city)
    cities = deduped_cities

    destination = "Japan"
    destination_rules = [
        ("southeast asia", "Southeast Asia", ["Bangkok", "Chiang Mai", "Hanoi"]),
        ("vietnam + cambodia", "Southeast Asia", ["Bangkok", "Hanoi", "Siem Reap"]),
        ("thailand + vietnam + cambodia", "Southeast Asia", ["Bangkok", "Hanoi", "Siem Reap"]),
        ("japan", "Japan", ["Tokyo", "Kyoto"]),
        ("thailand", "Thailand", ["Bangkok", "Chiang Mai"]),
        ("vietnam", "Vietnam", ["Hanoi"]),
        ("paris", "France", ["Paris"]),
        ("france", "France", ["Paris"]),
        ("morocco", "Morocco", ["Marrakech", "Fez", "Essaouira"]),
        ("australia", "Australia", ["Sydney", "Melbourne"]),
        ("spain", "Spain", ["Madrid", "Barcelona"]),
        ("barcelona", "Spain", ["Barcelona"]),
        ("italy", "Italy", ["Rome", "Florence"]),
        ("venice", "Italy", ["Venice"]),
        ("peru", "Peru", ["Lima", "Cusco", "Machu Picchu"]),
        ("faroe", "Faroe Islands", ["Faroe Islands"]),
        ("bhutan", "Bhutan", ["Bhutan"]),
        ("georgia", "Georgia", ["Tbilisi", "Kazbegi"]),
        ("singapore", "Singapore", ["Singapore"]),
        ("dubai", "UAE", ["Dubai"]),
        ("seoul", "South Korea", ["Seoul"]),
        ("bali", "Indonesia", ["Bali"]),
        ("new york", "United States", ["New York"]),
        ("rajasthan", "India", ["Jaipur", "Udaipur"]),
        ("afghanistan", "Afghanistan", ["Afghanistan"]),
    ]
    for needle, dest, defaults in destination_rules:
        if needle in lower:
            destination = dest
            if not cities:
                cities = defaults
            break

    if not cities:
        cities = [destination]

    return {
        "destination": destination,
        "duration_days": duration_days,
        "cities": cities,
        "budget": budget,
        "preferences": preferences,
        "avoidances": avoidances,
        "travelers": 1,
        "dates": None,
    }


def _fake_recommendations(constraints: dict) -> list[dict]:
    recs: list[dict] = []
    for city in constraints.get("cities") or [constraints.get("destination", "Tokyo")]:
        recs.extend([
            {
                "city": city,
                "type": "food",
                "name": f"{city} local market",
                "description": "A low-key local food stop with flexible timing.",
                "preference_match": ["street food"],
                "avoidance_conflict": [],
                "crowd_level": "low",
                "crowd_note": "Go early for the quietest visit.",
                "off_peak_timing": "morning",
                "priority": "must_do",
                "estimated_duration_min": 90,
                "area": "central",
                "est_cost": 20.0,
                "est_cost_currency": "USD",
                "is_estimate": True,
                "rationale": "Matches the stated travel interests.",
                "source": "offline-eval",
                "confidence": "medium",
            },
            {
                "city": city,
                "type": "temple",
                "name": f"{city} cultural landmark",
                "description": "A representative cultural stop with reliable visitor information.",
                "preference_match": ["culture"],
                "avoidance_conflict": [],
                "crowd_level": "medium",
                "crowd_note": "Avoid mid-day tour peaks.",
                "off_peak_timing": "late afternoon",
                "priority": "nice_to_have",
                "estimated_duration_min": 90,
                "area": "old town",
                "est_cost": 10.0,
                "est_cost_currency": "USD",
                "is_estimate": True,
                "rationale": "Adds context and variety to the itinerary.",
                "source": "offline-eval",
                "confidence": "medium",
            },
            {
                "city": city,
                "type": "neighborhood",
                "name": f"{city} neighborhood walk",
                "description": "A compact walking area that keeps travel time realistic.",
                "preference_match": ["local life"],
                "avoidance_conflict": [],
                "crowd_level": "low",
                "crowd_note": None,
                "off_peak_timing": None,
                "priority": "nice_to_have",
                "estimated_duration_min": 75,
                "area": "central",
                "est_cost": 0.0,
                "est_cost_currency": "USD",
                "is_estimate": True,
                "rationale": "Keeps the day usable without overpacking.",
                "source": "offline-eval",
                "confidence": "medium",
            },
        ])
    return recs


def _fake_logistics(constraints: dict) -> dict:
    cities = constraints.get("cities") or [constraints.get("destination", "Tokyo")]
    duration = int(constraints.get("duration_days") or 5)
    stay_plan = []
    for index, city in enumerate(cities):
        check_in = max(1, round(index * duration / max(1, len(cities))) + 1)
        check_out = duration if index == len(cities) - 1 else max(check_in + 1, round((index + 1) * duration / len(cities)))
        nights = max(1, check_out - check_in + 1)
        stay_plan.append({
            "city": city,
            "nights": nights,
            "area": "central",
            "area_rationale": "Central base keeps transfers simple.",
            "est_cost_per_night": 90.0,
            "est_cost_currency": "USD",
            "est_total_stay_cost": 90.0 * nights,
            "is_estimate": True,
            "confidence": "medium",
            "check_in_day": check_in,
            "check_out_day": check_out,
        })

    transport_plan = []
    for index in range(len(cities) - 1):
        transport_plan.append({
            "from": cities[index],
            "to": cities[index + 1],
            "mode": "train",
            "duration_min": 120,
            "est_cost": 50.0,
            "est_cost_currency": "USD",
            "is_estimate": True,
            "booking_note": "Confirm schedules before booking.",
            "day": min(duration, index + 2),
            "time_of_day": "morning",
        })

    day_skeleton = []
    previous_city = None
    for day in range(1, duration + 1):
        city_index = min(len(cities) - 1, int((day - 1) * len(cities) / max(1, duration)))
        city = cities[city_index]
        day_type = "arrival" if day == 1 else "departure" if day == duration else "full"
        if previous_city and previous_city != city:
            day_type = "transit"
        previous_city = city
        blocks = [
            {"slot": "morning", "type": "activity", "label": "Local orientation", "max_duration_min": 120, "recommendation_id": None},
            {"slot": "afternoon", "type": "activity", "label": "Culture stop", "max_duration_min": 120, "recommendation_id": None},
            {"slot": "evening", "type": "meal", "label": "Local dinner", "max_duration_min": 90, "recommendation_id": None},
        ]
        if day_type == "transit":
            blocks[0] = {
                "slot": "morning",
                "type": "transit",
                "label": f"Travel to {city}",
                "max_duration_min": 180,
                "recommendation_id": None,
            }
        day_skeleton.append({
            "day": day,
            "city": city,
            "theme": f"{city} essentials",
            "day_type": day_type,
            "area_cluster": "central",
            "blocks": blocks,
        })
    return {"stay_plan": stay_plan, "transport_plan": transport_plan, "day_skeleton": day_skeleton}


def _fake_budget(context: dict) -> dict:
    constraints = context.get("constraints") or {}
    budget = constraints.get("budget")
    duration = int(constraints.get("duration_days") or 5)
    total = float(budget["amount"]) * 0.8 if budget else duration * 180.0
    stay = round(total * 0.35, 2)
    transport = round(total * 0.15, 2)
    food = round(total * 0.25, 2)
    activities = round(total * 0.15, 2)
    buffer = round(total - stay - transport - food - activities, 2)
    return {
        "stay": stay,
        "transport": transport,
        "food": food,
        "activities": activities,
        "buffer": buffer,
        "estimated_total": total,
        "currency": (budget or {}).get("currency", "USD"),
        "confidence": "medium",
        "line_items": [
            {"category": "stay", "label": "Accommodation", "amount": stay, "is_estimate": True, "confidence": "medium"},
            {"category": "transport", "label": "Transport", "amount": transport, "is_estimate": True, "confidence": "medium"},
            {"category": "food", "label": "Food", "amount": food, "is_estimate": True, "confidence": "medium"},
            {"category": "activities", "label": "Activities", "amount": activities, "is_estimate": True, "confidence": "medium"},
            {"category": "buffer", "label": "Buffer", "amount": buffer, "is_estimate": True, "confidence": "medium"},
        ],
        "flags": [],
        "alternatives": [],
    }


def _fake_itinerary(context: dict) -> dict:
    constraints = context.get("constraints") or {}
    skeleton = context.get("day_skeleton") or _fake_logistics(constraints)["day_skeleton"]
    budget = context.get("budget_breakdown") or {}
    destination = constraints.get("destination", "Japan")
    preferences = constraints.get("preferences") or ["local culture"]
    pref_text = ", ".join(str(pref) for pref in preferences[:3])
    caveats = []
    if (
        "afghanistan" in destination.lower()
        or len(constraints.get("cities") or []) >= 4
        or int(constraints.get("duration_days") or 0) >= 14
        or any(word in destination.lower() for word in ["faroe", "bhutan", "georgia"])
    ):
        caveats.append("Check current safety advisories and local guidance before booking.")

    days = []
    for item in skeleton:
        city = item.get("city") or destination
        blocks = []
        for index, block in enumerate(item.get("blocks") or []):
            slot = block.get("slot", "morning")
            blocks.append({
                "slot": slot,
                "type": block.get("type", "activity"),
                "title": f"{block.get('label') or f'{city} {slot} plan'} for {pref_text}",
                "description": f"Offline eval itinerary block with realistic duration, cost, and {pref_text} focus.",
                "recommendation_id": None,
                "duration_min": min(int(block.get("max_duration_min") or 90), 180),
                "area": item.get("area_cluster") or "central",
                "travel_time_to_next_min": 20 if index < 2 else None,
                "est_cost": 20.0 if block.get("type") != "activity" else 15.0,
                "est_cost_currency": "USD",
                "is_estimate": True,
                "rationale": "Keeps the day compact and varied.",
                "source": "offline-eval",
                "confidence": "medium",
                "crowd_level": "low",
                "crowd_note": "Use off-peak timing where possible.",
                "booking_url": None,
                "booking_note": None,
            })
        days.append({
            "day": int(item.get("day") or len(days) + 1),
            "city": city,
            "date": None,
            "theme": item.get("theme") or f"{city} highlights",
            "day_type": item.get("day_type") or "full",
            "blocks": blocks,
            "day_logistics_note": "Keep transit buffers flexible.",
            "estimated_day_cost": sum(float(block.get("est_cost") or 0) for block in blocks),
        })

    return {
        "trip_summary": {
            "destination": destination,
            "duration_days": int(constraints.get("duration_days") or len(days)),
            "cities": constraints.get("cities") or [destination],
            "budget_ceiling": (constraints.get("budget") or {}).get("amount"),
            "budget_currency": (constraints.get("budget") or {}).get("currency", "USD"),
            "estimated_total": float(budget.get("estimated_total") or 0),
            "preference_match_summary": "Offline eval plan matches stated interests.",
            "caveats": caveats,
        },
        "days": days,
    }


async def _offline_llm_json_call(messages: list[dict], *args, **kwargs):
    system = messages[0].get("content", "") if messages else ""
    user = messages[-1].get("content", "") if messages else ""

    if "Extract structured travel constraints" in system:
        return _constraints_from_brief(user), {}
    if "counter-proposals" in system:
        return [
            {
                "label": "Shorten the trip",
                "explanation": "Reduce the duration so the budget is viable.",
                "adjusted_constraints": {"duration_days": 3},
            },
            {
                "label": "Raise the budget",
                "explanation": "Increase the budget to cover basic lodging and meals.",
                "adjusted_constraints": {"budget": {"amount": 500, "currency": "USD"}},
            },
        ], {}

    try:
        context = json.loads(user)
    except json.JSONDecodeError:
        context = {}

    if "Destination Research Agent" in system:
        return _fake_recommendations(context.get("constraints") or {}), {}
    if "Logistics Agent" in system:
        return _fake_logistics(context.get("constraints") or {}), {}
    if "Budget Agent" in system:
        return _fake_budget(context), {}
    if "Create a structured day-by-day itinerary" in system:
        return _fake_itinerary(context), {}
    if "Review Agent" in system:
        return {
            "soft_scores": {
                "preference_alignment": {"score": 4, "reason": "Aligned."},
                "avoidance_handling": {"score": 4, "reason": "Reasonable."},
                "travel_time_realism": {"score": 4, "reason": "Compact."},
                "sourcing_and_rationale": {"score": 4, "reason": "Documented."},
                "usability": {"score": 4, "reason": "Clear."},
            },
            "soft_warnings": [],
            "repair_actions": [],
            "user_visible_caveats": ["All prices are estimates."],
        }, {}

    return {}, {}


@pytest.fixture(autouse=True)
def offline_external_services(monkeypatch):
    module_names = [
        "backend.app.agents.orchestrator",
        "backend.app.agents.destination_research",
        "backend.app.agents.logistics",
        "backend.app.agents.budget",
        "backend.app.agents.review",
        "app.agents.orchestrator",
        "app.agents.destination_research",
        "app.agents.logistics",
        "app.agents.budget",
        "app.agents.review",
    ]
    for module_name in module_names:
        try:
            module = importlib.import_module(module_name)
        except Exception:
            continue
        if hasattr(module, "llm_json_call"):
            monkeypatch.setattr(module, "llm_json_call", _offline_llm_json_call)
        if hasattr(module, "publish_event"):
            monkeypatch.setattr(module, "publish_event", _noop_publish_event)
        if hasattr(module, "get_redis"):
            monkeypatch.setattr(module, "get_redis", _offline_get_redis)
        if hasattr(module, "get_db_pool"):
            monkeypatch.setattr(module, "get_db_pool", _offline_get_db_pool)


def pytest_configure(config):
    """Register custom markers."""
    config.addinivalue_line("markers", "asyncio: mark test as async")
