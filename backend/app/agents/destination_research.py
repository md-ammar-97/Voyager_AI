"""
DestinationResearchAgent — finds what to do and matches it to user constraints.
Writes: recommendations[]

Semantic cache: keyed on (destination, sorted_preferences, sorted_avoidances).
TTL: 7 days. Skipped when a repair_instruction is provided.
"""

import hashlib
import json
import logging
from typing import Optional

from app.models.plan_state import Constraints, Recommendation
from app.redis_client import PlanStateStore, get_redis
from .llm_client import llm_json_call

logger = logging.getLogger(__name__)

_CACHE_TTL = 7 * 24 * 3600  # 7 days


def _cache_key(constraints: Constraints) -> str:
    prefs = ",".join(sorted(constraints.preferences))
    avoids = ",".join(sorted(constraints.avoidances))
    payload = f"{constraints.destination.lower()}|{prefs}|{avoids}"
    digest = hashlib.sha256(payload.encode()).hexdigest()[:24]
    return f"dest_cache:{digest}"

_SYSTEM = """You are the Voyager AI Destination Research Agent. Research travel recommendations for the given destination.

For each city in the constraints:
- Find 4-8 POIs, food experiences, temples, neighborhoods, or local experiences
- Match items to the user's stated preferences
- Actively handle crowd avoidances: either exclude crowded places, suggest off-peak alternatives, or flag with crowd_note
- Assign crowd_level ("low", "medium", "high") to every item
- Include must_do AND nice_to_have items
- Attach a clear rationale (why this fits the user's constraints) and a source
- Vary recommendation types across the cities

If a repair_instruction is provided, focus your changes on fixing that specific issue.

Return ONLY valid JSON as an array of Recommendation objects:
[
  {
    "city": str,
    "type": "temple|shrine|food|restaurant|market|neighborhood|experience|museum|park|accommodation_area|transport_hub|viewpoint|other",
    "name": str,
    "description": str,
    "preference_match": [str],
    "avoidance_conflict": [str],
    "crowd_level": "low|medium|high",
    "crowd_note": str|null,
    "off_peak_timing": str|null,
    "priority": "must_do|nice_to_have",
    "estimated_duration_min": int,
    "area": str,
    "est_cost": number|null,
    "est_cost_currency": "USD",
    "is_estimate": true,
    "rationale": str,
    "source": str,
    "confidence": "high|medium|low"
  }
]
"""


class DestinationResearchAgent:
    def __init__(self, store: PlanStateStore):
        self.store = store

    async def run(
        self,
        request_id: str,
        constraints: Constraints,
        tools,
        repair_instruction: Optional[str] = None,
    ) -> list[Recommendation]:
        from app.config import get_settings
        settings = get_settings()

        # Semantic cache lookup — skip on repair or when dates are present
        cache_key = _cache_key(constraints)
        use_cache = repair_instruction is None and constraints.dates is None
        if use_cache:
            try:
                redis = await get_redis()
                cached = await redis.get(cache_key)
                if cached:
                    raw_list = json.loads(cached)
                    recs = [Recommendation(**item) for item in raw_list]
                    logger.info("dest_cache HIT for %s (%d recs)", cache_key, len(recs))
                    return recs
            except Exception as exc:
                logger.warning("dest_cache read failed (non-fatal): %s", exc)

        # Gather web search results for each city
        search_context = {}
        for city in constraints.cities[:4]:  # Cap at 4 cities to control tokens
            queries = [
                f"{city} {' '.join(constraints.preferences[:3])} travel tips",
                f"{city} hidden gems low crowd {' '.join(constraints.avoidances[:2])}",
            ]
            results = []
            for q in queries:
                try:
                    r = await tools.web_search(q)
                    results.extend(r[:3])
                except Exception as exc:
                    logger.warning("Search failed for '%s': %s", q, exc)
            search_context[city] = [{"title": r.title, "snippet": r.snippet, "url": r.url} for r in results[:6]]

        context = {
            "constraints": constraints.model_dump(mode="json"),
            "search_results": search_context,
        }
        if repair_instruction:
            context["repair_instruction"] = repair_instruction

        messages = [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]

        raw, _usage = await llm_json_call(
            messages,
            model=settings.groq_model_frontier,
            temperature=0.4,
            max_tokens=3000,
        )

        if not isinstance(raw, list):
            logger.warning("Destination Research returned non-list: %s", type(raw))
            return []

        recommendations = []
        for item in raw:
            try:
                rec = Recommendation(**item)
                # Attempt places_lookup to enrich with lat/lng for map rendering
                if rec.lat is None:
                    try:
                        detail = await tools.places_lookup(rec.name, rec.city)
                        if detail.lat is not None:
                            rec = rec.model_copy(update={"lat": detail.lat, "lng": detail.lng})
                    except Exception:
                        pass
                recommendations.append(rec)
            except Exception as exc:
                logger.warning("Invalid recommendation: %s — %s", exc, item)

        # Validate: at least 2 items per city
        cities_covered = {r.city.lower() for r in recommendations}
        for city in constraints.cities:
            if city.lower() not in cities_covered:
                logger.warning("City %s not covered in recommendations", city)

        # Write to semantic cache (fire-and-forget, non-fatal)
        if use_cache and recommendations:
            try:
                redis = await get_redis()
                payload = json.dumps([r.model_dump(mode="json") for r in recommendations])
                await redis.set(cache_key, payload, ex=_CACHE_TTL)
                logger.info("dest_cache WRITE for %s (%d recs)", cache_key, len(recommendations))
            except Exception as exc:
                logger.warning("dest_cache write failed (non-fatal): %s", exc)

        return recommendations
