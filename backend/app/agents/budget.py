"""
BudgetAgent — keeps the plan within budget.
All arithmetic is done in code, not by an LLM.
Writes: budget_breakdown, flags[], alternatives[]
"""

import json
import logging
from typing import Optional

from app.models.plan_state import (
    BudgetAlternative,
    BudgetBreakdown,
    BudgetFlag,
    BudgetLineItem,
    Constraints,
    Recommendation,
    StaySegment,
    TransportSegment,
)
from app.redis_client import PlanStateStore, publish_event
from app.sse.events import make_budget_tick
from .llm_client import llm_json_call

logger = logging.getLogger(__name__)

_PHASE2_SYSTEM = """You are the Voyager AI Budget Agent. Estimate travel costs for the trip.

Based on the constraints and logistics data, produce:
- Per-category cost estimates (stay, transport, food, activities, buffer)
- Line items for each major cost
- Flags for categories that look high
- Alternative suggestions for flagged categories

Rules:
- ALL arithmetic must be returned as numbers. The system will verify totals in code.
- Never claim exact live prices — always mark is_estimate=true.
- Buffer should be 8-10% of (stay+transport+food+activities).
- Flag any category that exceeds its typical band for the destination.

Return ONLY valid JSON:
{
  "stay": number, "transport": number, "food": number, "activities": number, "buffer": number,
  "estimated_total": number, "currency": "USD",
  "confidence": "high|medium|low",
  "line_items": [
    {"category": "stay|transport|food|activities|buffer", "label": str, "amount": number, "is_estimate": true, "confidence": "medium"}
  ],
  "flags": [
    {"category": str, "issue": str, "delta": number, "severity": "warning|critical"}
  ],
  "alternatives": [
    {
      "replaces_flag_index": int,
      "suggestion": str, "estimated_saving": number,
      "affects_agent": "Logistics|Destination Research",
      "repair_instruction": str
    }
  ]
}
"""


class BudgetAgent:
    def __init__(self, store: PlanStateStore):
        self.store = store

    async def phase1(
        self,
        request_id: str,
        constraints: Constraints,
        tools,
        repair_instruction: Optional[str] = None,
    ) -> Optional[BudgetBreakdown]:
        """Fast rough estimate — runs before logistics completes."""
        if not constraints.budget:
            return None

        # Rough category bands for an early estimate.
        stay_pct, transport_pct, food_pct, activities_pct = 0.40, 0.15, 0.25, 0.12

        stay = round(constraints.budget.amount * stay_pct, 2)
        transport = round(constraints.budget.amount * transport_pct, 2)
        food = round(constraints.budget.amount * food_pct, 2)
        activities = round(constraints.budget.amount * activities_pct, 2)
        buffer = round((stay + transport + food + activities) * 0.09, 2)
        total = stay + transport + food + activities + buffer

        await publish_event(request_id, make_budget_tick("stay", stay, constraints.budget.currency, stay))
        await publish_event(request_id, make_budget_tick("transport", transport, constraints.budget.currency, stay + transport))
        await publish_event(request_id, make_budget_tick("food", food, constraints.budget.currency, stay + transport + food))
        await publish_event(request_id, make_budget_tick("activities", activities, constraints.budget.currency, total - buffer))

        within = total <= constraints.budget.amount
        return BudgetBreakdown(
            stay=stay, transport=transport, food=food, activities=activities, buffer=buffer,
            estimated_total=total, currency=constraints.budget.currency,
            within_budget=within, overage=max(0, total - constraints.budget.amount),
            budget_ceiling=constraints.budget.amount,
            is_estimate=True, confidence="low",
            line_items=[
                BudgetLineItem(category="stay", label=f"Accommodation ({constraints.duration_days} nights)", amount=stay, is_estimate=True, confidence="low"),
                BudgetLineItem(category="transport", label="Inter-city + local transport", amount=transport, is_estimate=True, confidence="low"),
                BudgetLineItem(category="food", label="Meals & dining", amount=food, is_estimate=True, confidence="low"),
                BudgetLineItem(category="activities", label="Activities & experiences", amount=activities, is_estimate=True, confidence="low"),
                BudgetLineItem(category="buffer", label="Contingency buffer (9%)", amount=buffer, is_estimate=True, confidence="low"),
            ],
        )

    async def phase2(
        self,
        request_id: str,
        constraints: Constraints,
        tools,
        stay_plan: list[StaySegment],
        transport_plan: list[TransportSegment],
        recommendations: list[Recommendation],
        repair_instruction: Optional[str] = None,
    ) -> Optional[BudgetBreakdown]:
        """Detailed estimate using logistics data."""
        from app.config import get_settings
        settings = get_settings()

        # Compute stay cost from stay plan (in code)
        stay_total = sum(s.est_total_stay_cost for s in stay_plan)
        # Convert to USD if needed (simplified — use rate 1:1 for now)
        transport_total = sum(t.est_cost for t in transport_plan)

        context = {
            "constraints": constraints.model_dump(mode="json"),
            "stay_total_from_plan": stay_total,
            "transport_total_from_plan": transport_total,
            "stay_plan": [s.model_dump(mode="json") for s in stay_plan],
            "transport_plan": [t.model_dump(mode="json", by_alias=True) for t in transport_plan],
            "recommendation_costs": [
                {"name": r.name, "city": r.city, "est_cost": r.est_cost, "type": r.type}
                for r in recommendations if r.est_cost is not None
            ],
        }
        if repair_instruction:
            context["repair_instruction"] = repair_instruction

        messages = [
            {"role": "system", "content": _PHASE2_SYSTEM},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]

        try:
            raw, _usage = await llm_json_call(
                messages,
                model=settings.groq_model_fast,
                temperature=0.0,
                max_tokens=2000,
            )
        except Exception as exc:
            logger.warning("Budget phase2 LLM failed: %s", exc)
            return await self.phase1(request_id, constraints, tools, repair_instruction)

        # Override with code-computed values where we have them
        raw["stay"] = round(stay_total if stay_total > 0 else raw.get("stay", 0), 2)
        raw["transport"] = round(transport_total if transport_total > 0 else raw.get("transport", 0), 2)

        # Recompute total in code
        stay = raw["stay"]
        transport = raw["transport"]
        food = round(float(raw.get("food", 0)), 2)
        activities = round(float(raw.get("activities", 0)), 2)
        buffer = round((stay + transport + food + activities) * 0.09, 2)
        total = stay + transport + food + activities + buffer

        raw["buffer"] = buffer
        raw["estimated_total"] = total
        raw["currency"] = constraints.budget.currency if constraints.budget else "USD"

        # Budget status
        budget_ceiling = constraints.budget.amount if constraints.budget else None
        within = (total <= budget_ceiling) if budget_ceiling else True
        raw["within_budget"] = within
        raw["overage"] = max(0, total - budget_ceiling) if budget_ceiling else 0
        raw["budget_ceiling"] = budget_ceiling
        raw["is_estimate"] = True

        try:
            line_items = [BudgetLineItem(**li) for li in raw.get("line_items", [])]
            flags = [BudgetFlag(**f) for f in raw.get("flags", [])]
            alternatives = [BudgetAlternative(**a) for a in raw.get("alternatives", [])]

            breakdown = BudgetBreakdown(
                stay=stay, transport=transport, food=food, activities=activities, buffer=buffer,
                estimated_total=total,
                currency=raw["currency"],
                within_budget=within,
                overage=raw["overage"],
                budget_ceiling=budget_ceiling,
                is_estimate=True,
                confidence=raw.get("confidence", "medium"),
                line_items=line_items,
                flags=flags,
                alternatives=alternatives,
            )
        except Exception as exc:
            logger.warning("BudgetBreakdown construction failed: %s", exc)
            return await self.phase1(request_id, constraints, tools, repair_instruction)

        # Publish final budget tick
        await publish_event(request_id, make_budget_tick("total", total, breakdown.currency, total))
        return breakdown
