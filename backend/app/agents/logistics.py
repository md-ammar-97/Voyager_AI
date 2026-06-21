"""
LogisticsAgent — makes the plan physically realistic.
Writes: stay_plan, transport_plan, day_skeleton
"""

import json
import logging
from typing import Optional

from app.models.plan_state import (
    Constraints,
    DaySkeleton,
    SkeletonBlock,
    StaySegment,
    TransportSegment,
)
from app.redis_client import PlanStateStore, publish_event
from .llm_client import llm_json_call

logger = logging.getLogger(__name__)

_SYSTEM = """You are the Voyager AI Logistics Agent. Create a realistic physical plan for the trip.

Given the constraints and any search context:
1. Recommend a stay area per city with rationale (access to attractions, value, proximity)
2. Allocate nights: arrival city gets first night(s); proportional to city recommendations
3. Plan inter-city transport: mode (shinkansen, train, bus, ferry), duration, cost estimate
4. Create a day skeleton: ordered days with city, theme, and time blocks
5. Cluster same-area activities on the same day to minimize backtracking
6. Arrival/departure days should be lighter (max 2 activity blocks)
7. Every day with a city change must have a transit block in the skeleton

Return ONLY valid JSON:
{
  "stay_plan": [
    {
      "city": str, "nights": int, "area": str, "area_rationale": str,
      "est_cost_per_night": number, "est_cost_currency": "USD",
      "est_total_stay_cost": number, "is_estimate": true, "confidence": "medium",
      "check_in_day": int, "check_out_day": int
    }
  ],
  "transport_plan": [
    {
      "from": str, "to": str, "mode": "shinkansen|train|subway|bus|ferry|taxi|flight|walk|other",
      "duration_min": int, "est_cost": number, "est_cost_currency": "USD",
      "is_estimate": true, "booking_note": str|null,
      "day": int, "time_of_day": "morning|afternoon|evening|flexible"
    }
  ],
  "day_skeleton": [
    {
      "day": int, "city": str, "theme": str,
      "day_type": "arrival|full|transit|departure|flexible",
      "area_cluster": str|null,
      "blocks": [
        {
          "slot": "morning|afternoon|evening",
          "type": "activity|transit|meal|accommodation",
          "label": str|null, "max_duration_min": int,
          "recommendation_id": null
        }
      ]
    }
  ]
}
"""


class LogisticsAgent:
    def __init__(self, store: PlanStateStore):
        self.store = store

    async def run(
        self,
        request_id: str,
        constraints: Constraints,
        tools,
        repair_instruction: Optional[str] = None,
    ) -> tuple[list[StaySegment], list[TransportSegment], list[DaySkeleton]]:
        from app.config import get_settings
        settings = get_settings()

        # Gather routing data for inter-city pairs
        routing_context = {}
        cities = constraints.cities
        for i in range(len(cities) - 1):
            key = f"{cities[i]}→{cities[i+1]}"
            try:
                route = await tools.routing(cities[i], cities[i + 1], "train")
                routing_context[key] = {
                    "duration_min": route.duration_min,
                    "is_estimate": route.is_estimate,
                }
            except Exception as exc:
                logger.warning("Routing lookup failed %s: %s", key, exc)

        # Gather hotel data
        hotel_context = {}
        for city in cities:
            try:
                hotel = await tools.hotel_data(city, "central", 1)
                hotel_context[city] = {
                    "est_cost_per_night": hotel.est_cost_per_night,
                    "currency": hotel.currency,
                    "confidence": hotel.confidence,
                }
            except Exception as exc:
                logger.warning("Hotel data failed %s: %s", city, exc)

        context = {
            "constraints": constraints.model_dump(mode="json"),
            "routing": routing_context,
            "hotel_estimates": hotel_context,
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
            temperature=0.1,
            max_tokens=3000,
        )

        stay_plan: list[StaySegment] = []
        transport_plan: list[TransportSegment] = []
        day_skeleton: list[DaySkeleton] = []

        for item in raw.get("stay_plan", []):
            try:
                stay_plan.append(StaySegment(**item))
            except Exception as exc:
                logger.warning("Invalid stay segment: %s", exc)

        for item in raw.get("transport_plan", []):
            try:
                transport_plan.append(TransportSegment(**item))
            except Exception as exc:
                logger.warning("Invalid transport segment: %s", exc)

        for item in raw.get("day_skeleton", []):
            try:
                blocks = [SkeletonBlock(**b) for b in item.get("blocks", [])]
                item_copy = {k: v for k, v in item.items() if k != "blocks"}
                day_skeleton.append(DaySkeleton(blocks=blocks, **item_copy))
            except Exception as exc:
                logger.warning("Invalid day skeleton: %s", exc)

        # Publish logistics stream events for each transport segment
        for seg in transport_plan:
            await publish_event(request_id, {
                "event": "logistics_stream",
                "from": seg.from_,
                "to": seg.to,
                "mode": seg.mode,
                "duration_min": seg.duration_min,
                "est_cost": seg.est_cost,
            })

        return stay_plan, transport_plan, day_skeleton
