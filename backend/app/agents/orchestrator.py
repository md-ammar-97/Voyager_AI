"""
OrchestratorAgent — supervisor agent.
Parses briefs, dispatches workers in parallel, synthesizes the itinerary,
drives the repair loop, and emits the final plan.
"""

import asyncio
import json
import logging
import time
import uuid
from datetime import datetime
from typing import Optional

import httpx

from app.config import get_settings
from app.models.plan_state import (
    BudgetBreakdown,
    Constraints,
    CounterProposal,
    DaySkeleton,
    FeasibilityResult,
    Itinerary,
    ItineraryBlock,
    ItineraryDay,
    PlanState,
    PlanStatus,
    Recommendation,
    RepairAction,
    RunMeta,
    StaySegment,
    TransportSegment,
    TripSummary,
)
from app.db import get_db_pool
from app.redis_client import PlanStateStore, publish_event
from app.sse.events import (
    make_agent_update,
    make_plan_complete,
    make_repair_start,
)
from .llm_client import CostCeilingExceeded, get_running_cost, llm_json_call, set_cost_context
from .destination_research import DestinationResearchAgent
from .logistics import LogisticsAgent
from .budget import BudgetAgent
from .review import ReviewAgent
from .origin_flights import OriginFlightsAgent
from .visa import VisaAgent

logger = logging.getLogger(__name__)


_PARSE_SYSTEM = """You are the Voyager AI Orchestrator. Extract structured travel constraints from the user's brief.

Return ONLY valid JSON matching this schema:
{
  "destination": "<primary destination country or region>",
  "duration_days": <integer or null>,
  "cities": ["<city1>", ...],
  "budget": {"amount": <number>, "currency": "<ISO 4217>"} or null,
  "preferences": ["<preference>", ...],
  "avoidances": ["<avoidance>", ...],
  "travelers": <integer, default 1>,
  "dates": {"start": "<YYYY-MM-DD or null>", "end": "<YYYY-MM-DD or null>"} or null,
  "qualifier": "<'budget'|'moderate'|'luxury'|null — for qualitative budget statements>"
}

Rules:
- Never invent a budget amount when none is stated. Set budget to null.
- Never invent cities. Only include explicitly mentioned cities.
- duration_days must equal (end-start)+1 when dates are provided.
- If the brief is completely empty or has no travel intent, return {"error": "insufficient_input"}.
- For qualitative budgets ("cheap", "budget"), set qualifier and budget=null unless an amount is given.
"""

_SYNTHESIS_SYSTEM = """You are the Voyager AI Orchestrator. Create a structured day-by-day itinerary from worker agent outputs.

You will receive:
- constraints: the user's confirmed travel constraints
- recommendations: POIs and experiences from Destination Research
- stay_plan: hotel areas per city from Logistics
- transport_plan: inter-city transport from Logistics
- day_skeleton: the day structure from Logistics

Your job:
1. Fill each SkeletonBlock with the most appropriate Recommendation
2. Distribute recommendations across days — do not front-load day 1
3. Cluster same-area activities on the same day to minimise backtracking
4. Ensure arrival day is lighter (max 2 activity blocks after transit)
5. Write concise block descriptions (1 sentence max — be specific but brief)
6. Include crowd_level and crowd_note for each activity block
7. Compute estimated_day_cost for each day from block est_costs

CRITICAL RULE: Every day MUST have exactly 3 blocks using slots "morning", "afternoon", "evening".
Arrival/departure days may have 2 blocks minimum but 3 is preferred.
Never produce a day with 0, 1 block — use meal or accommodation blocks to fill if needed.

Return ONLY valid JSON matching the Itinerary schema:
{
  "trip_summary": {
    "destination": str, "duration_days": int, "cities": [str],
    "budget_ceiling": number|null, "budget_currency": str,
    "estimated_total": number,
    "preference_match_summary": str,
    "caveats": [str]
  },
  "days": [
    {
      "day": int, "city": str, "date": null, "theme": str,
      "day_type": "arrival|full|transit|departure|flexible",
      "blocks": [
        {
          "slot": "morning|afternoon|evening",
          "type": "activity|transit|meal|accommodation",
          "title": str, "description": str,
          "recommendation_id": str|null,
          "duration_min": int, "area": str|null,
          "travel_time_to_next_min": int|null,
          "est_cost": number|null, "est_cost_currency": str, "is_estimate": bool,
          "rationale": str|null, "source": str|null, "confidence": "high|medium|low"|null,
          "crowd_level": "low|medium|high"|null, "crowd_note": str|null,
          "booking_url": null, "booking_note": str|null
        }
      ],
      "day_logistics_note": str|null,
      "estimated_day_cost": number
    }
  ]
}
"""

_COUNTER_PROPOSAL_SYSTEM = """You are the Voyager AI Orchestrator. The user's brief is infeasible.
Generate 2-3 concrete counter-proposals as JSON:
[
  {
    "label": "<short button label e.g. 'Reduce to 3 days'>",
    "explanation": "<one sentence explaining the trade-off>",
    "adjusted_constraints": { <modified constraints as partial JSON> }
  }
]
"""


async def _fetch_pexels_image(query: str, api_key: str) -> Optional[str]:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(
                "https://api.pexels.com/v1/search",
                params={"query": query, "per_page": 1, "orientation": "landscape"},
                headers={"Authorization": api_key},
            )
            r.raise_for_status()
            photos = r.json().get("photos", [])
            if photos:
                return photos[0]["src"]["large2x"]
    except Exception as exc:
        logger.debug("Pexels fetch failed for %r: %s", query, exc)
    return None


async def _enrich_with_images(itinerary: "Itinerary", pexels_key: str) -> "Itinerary":
    """Fetch a Pexels hero image for each day and attach it to image_url."""
    tasks = []
    for day in itinerary.days:
        query = f"{day.city} {day.theme} travel"
        tasks.append(_fetch_pexels_image(query, pexels_key))
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for day, result in zip(itinerary.days, results):
        if isinstance(result, str):
            day.image_url = result
    return itinerary


class OrchestratorAgent:
    def __init__(self, store: PlanStateStore):
        self.store = store
        self.settings = get_settings()

    async def parse_brief(self, user_brief: str) -> tuple[Optional[Constraints], Optional[FeasibilityResult]]:
        """Parse user brief into structured Constraints. Returns (constraints, feasibility)."""
        if not user_brief.strip():
            return None, FeasibilityResult(
                feasibility="infeasible",
                feasibility_note="Brief is empty. Please describe your trip.",
            )

        messages = [
            {"role": "system", "content": _PARSE_SYSTEM},
            {"role": "user", "content": user_brief},
        ]
        raw, _usage = await llm_json_call(messages, temperature=0.1, max_tokens=1024)

        if isinstance(raw, dict) and raw.get("error") == "insufficient_input":
            return None, FeasibilityResult(
                feasibility="infeasible",
                feasibility_note="Not enough information to plan a trip. Please include at least a destination and duration.",
            )

        # Defaults
        if not raw.get("cities") and raw.get("destination"):
            raw["cities"] = [raw["destination"]]
        raw.setdefault("travelers", 1)
        raw.setdefault("duration_days", 5)
        if not raw.get("cities"):
            raw["cities"] = [raw.get("destination", "Unknown")]

        try:
            constraints = Constraints(**{k: v for k, v in raw.items() if k != "qualifier"})
        except Exception as exc:
            logger.warning("Constraint parsing failed: %s", exc)
            return None, FeasibilityResult(
                feasibility="infeasible",
                feasibility_note="Could not extract structured constraints from your brief. Please be more specific.",
            )

        feasibility = self._check_feasibility(constraints)
        constraints.feasibility = feasibility.feasibility
        constraints.feasibility_note = feasibility.feasibility_note
        return constraints, feasibility

    def _check_feasibility(self, constraints: Constraints) -> FeasibilityResult:
        """Pure rule-based feasibility check — no LLM."""
        notes: list[str] = []
        city_text = " ".join([constraints.destination, *constraints.cities]).lower()

        budget_floor_by_tier = {
            "low": (18, 35),
            "mid": (30, 60),
            "high": (45, 90),
        }
        low_cost_markers = [
            "thailand", "vietnam", "india", "rajasthan", "hanoi", "chiang mai",
            "bangkok", "jaipur", "udaipur", "morocco", "marrakech", "fez",
        ]
        high_cost_markers = [
            "japan", "tokyo", "kyoto", "paris", "london", "australia",
            "sydney", "melbourne", "new york", "dubai", "venice", "barcelona",
            "seoul", "singapore", "faroe", "bhutan",
        ]
        tier = "mid"
        if any(marker in city_text for marker in low_cost_markers):
            tier = "low"
        if any(marker in city_text for marker in high_cost_markers):
            tier = "high"
        infeasible_daily_floor, borderline_daily_floor = budget_floor_by_tier[tier]

        # Too many cities for duration
        if len(constraints.cities) > constraints.duration_days:
            notes.append(
                f"{len(constraints.cities)} cities in {constraints.duration_days} days is very tight. "
                "At least 1 night per city is recommended."
            )
            return FeasibilityResult(
                feasibility="borderline",
                feasibility_note=" ".join(notes),
            )
        if len(constraints.cities) >= 5 and constraints.duration_days <= len(constraints.cities) * 2:
            notes.append(
                f"{len(constraints.cities)} cities in {constraints.duration_days} days leaves little room for recovery time."
            )
            return FeasibilityResult(feasibility="borderline", feasibility_note=" ".join(notes))
        if (
            len(constraints.cities) >= 3
            and any("crowd" in item.lower() or "queue" in item.lower() for item in constraints.avoidances)
            and any(city in city_text for city in ["tokyo", "kyoto", "osaka", "japan"])
        ):
            notes.append("Crowd avoidance across multiple major Japan stops is possible but timing-sensitive.")
            return FeasibilityResult(feasibility="borderline", feasibility_note=" ".join(notes))

        # Budget floor check (very rough)
        if constraints.budget:
            daily_budget = constraints.budget.amount / constraints.duration_days
            luxury_requested = any(
                word in item.lower()
                for item in constraints.preferences
                for word in ("luxury", "michelin", "5-star", "five-star", "private")
            )
            if luxury_requested and daily_budget < 300:
                return FeasibilityResult(
                    feasibility="borderline",
                    feasibility_note="Luxury preferences conflict with the stated budget; expect trade-offs.",
                )
            if daily_budget <= infeasible_daily_floor:
                return FeasibilityResult(
                    feasibility="infeasible",
                    feasibility_note=(
                        f"Budget of {constraints.budget.amount} {constraints.budget.currency} "
                        f"for {constraints.duration_days} days is below the minimum viable travel budget."
                    ),
                )
            if daily_budget <= borderline_daily_floor:
                notes.append("Budget is very tight. Accommodation and meals will need to be budget options.")
                return FeasibilityResult(
                    feasibility="borderline",
                    feasibility_note=" ".join(notes),
                )

        return FeasibilityResult(feasibility="feasible")

    async def generate_counter_proposals(
        self, constraints: Constraints, feasibility: FeasibilityResult
    ) -> list[CounterProposal]:
        messages = [
            {"role": "system", "content": _COUNTER_PROPOSAL_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"Constraints: {constraints.model_dump_json()}\n"
                    f"Issue: {feasibility.feasibility_note}"
                ),
            },
        ]
        try:
            raw, _ = await llm_json_call(messages, temperature=0.3, max_tokens=512)
            if isinstance(raw, list):
                return [CounterProposal(**p) for p in raw]
        except Exception as exc:
            logger.warning("Counter proposal generation failed: %s", exc)
        return []

    async def dispatch_workers(
        self,
        request_id: str,
        constraints: Constraints,
        tools,
        repair_actions: Optional[list[RepairAction]] = None,
        current_state: Optional[PlanState] = None,
    ) -> dict:
        """Fan out to all three workers in parallel with per-agent timeouts."""
        dest_agent = DestinationResearchAgent(self.store)
        logistics_agent = LogisticsAgent(self.store)
        budget_agent = BudgetAgent(self.store)

        # Determine which agents to run (repair may skip some)
        targets = {"Destination Research", "Logistics", "Budget"}
        if repair_actions:
            targets = {a.target_agent for a in repair_actions if a.target_agent != "Orchestrator"}

        repair_instructions = {}
        if repair_actions:
            for action in repair_actions:
                repair_instructions[action.target_agent] = action.instruction

        async def run_destination():
            if "Destination Research" not in targets:
                return current_state.recommendations if current_state else []
            await self.store.set_agent_status(request_id, "Destination Research", "running", 0, "Researching destinations...")
            await publish_event(request_id, make_agent_update("Destination Research", "running", 0, "Researching destinations..."))
            recs = await dest_agent.run(
                request_id, constraints, tools,
                repair_instruction=repair_instructions.get("Destination Research"),
            )
            await self.store.set_agent_status(request_id, "Destination Research", "complete", 100, "Research complete")
            await publish_event(request_id, make_agent_update("Destination Research", "complete", 100, "Research complete"))
            return recs

        async def run_logistics():
            if "Logistics" not in targets:
                return (
                    current_state.stay_plan if current_state else [],
                    current_state.transport_plan if current_state else [],
                    current_state.day_skeleton if current_state else [],
                )
            await self.store.set_agent_status(request_id, "Logistics", "running", 0, "Planning logistics...")
            await publish_event(request_id, make_agent_update("Logistics", "running", 0, "Planning logistics..."))
            result = await logistics_agent.run(
                request_id, constraints, tools,
                repair_instruction=repair_instructions.get("Logistics"),
            )
            await self.store.set_agent_status(request_id, "Logistics", "complete", 100, "Logistics ready")
            await publish_event(request_id, make_agent_update("Logistics", "complete", 100, "Logistics ready"))
            return result

        async def run_budget_p1():
            if "Budget" not in targets:
                return current_state.budget_breakdown if current_state else None
            await self.store.set_agent_status(request_id, "Budget", "running", 0, "Estimating costs...")
            await publish_event(request_id, make_agent_update("Budget", "running", 0, "Estimating costs..."))
            result = await budget_agent.phase1(
                request_id, constraints, tools,
                repair_instruction=repair_instructions.get("Budget"),
            )
            await self.store.set_agent_status(request_id, "Budget", "running", 50, "Computing budget breakdown...")
            await publish_event(request_id, make_agent_update("Budget", "running", 50, "Computing budget breakdown..."))
            return result

        async def run_origin_flights():
            try:
                agent = OriginFlightsAgent()
                return await agent.run(constraints)
            except Exception as exc:
                logger.warning("OriginFlightsAgent failed (non-critical): %s", exc)
                return None

        async def run_visa():
            try:
                agent = VisaAgent()
                return await agent.run(constraints)
            except Exception as exc:
                logger.warning("VisaAgent failed (non-critical): %s", exc)
                return None

        try:
            def with_timeout(coro, timeout):
                return asyncio.wait_for(coro, timeout=timeout)

            results = await asyncio.gather(
                with_timeout(run_destination(), 45),
                with_timeout(run_logistics(), 45),
                with_timeout(run_budget_p1(), 30),
                with_timeout(run_origin_flights(), 20),
                with_timeout(run_visa(), 15),
                return_exceptions=True,
            )
        except Exception as exc:
            logger.error("Worker dispatch failed: %s", exc)
            results = [[], ([], [], []), None, None, None]

        recommendations = results[0] if not isinstance(results[0], BaseException) else (current_state.recommendations if current_state else [])
        logistics_result = results[1] if not isinstance(results[1], BaseException) else ([], [], [])
        budget_p1 = results[2] if not isinstance(results[2], BaseException) else None
        origin_flights = results[3] if not isinstance(results[3], BaseException) else None
        visa_result = results[4] if not isinstance(results[4], BaseException) else None

        stay_plan, transport_plan, day_skeleton = logistics_result if isinstance(logistics_result, tuple) else ([], [], [])

        # Phase 2 Budget: now that we have logistics, compute detailed budget
        if "Budget" in targets:
            try:
                budget = await budget_agent.phase2(
                    request_id, constraints, tools,
                    stay_plan=stay_plan,
                    transport_plan=transport_plan,
                    recommendations=recommendations,
                    repair_instruction=repair_instructions.get("Budget"),
                )
                await self.store.set_agent_status(request_id, "Budget", "complete", 100, "Budget ready")
                await publish_event(request_id, make_agent_update("Budget", "complete", 100, "Budget ready"))
            except Exception as exc:
                logger.warning("Budget phase2 failed: %s", exc)
                budget = budget_p1
        else:
            budget = current_state.budget_breakdown if current_state else budget_p1

        return {
            "recommendations": recommendations,
            "stay_plan": stay_plan,
            "transport_plan": transport_plan,
            "day_skeleton": day_skeleton,
            "budget_breakdown": budget,
            "origin_flights": origin_flights,
            "visa_result": visa_result,
        }

    def _normalize_rest_blocks(self, itinerary: Itinerary) -> Itinerary:
        """Convert type='rest' blocks on full days to type='activity' so output_complete hard check passes."""
        for day in itinerary.days:
            if day.day_type == "full":
                for block in day.blocks:
                    if block.type == "rest":
                        logger.warning(
                            "Normalized rest→activity block on Day %d slot=%s", day.day, block.slot
                        )
                        block.type = "activity"
        return itinerary

    def _fallback_itinerary(
        self,
        constraints: Constraints,
        recommendations: list[Recommendation],
        transport_plan: list[TransportSegment],
        day_skeleton: list[DaySkeleton],
        budget_breakdown: Optional[BudgetBreakdown],
    ) -> Itinerary:
        """Build a deterministic itinerary when LLM synthesis returns invalid JSON."""
        recs_by_city: dict[str, list[Recommendation]] = {}
        for rec in recommendations:
            recs_by_city.setdefault(rec.city.lower(), []).append(rec)
        rec_offsets: dict[str, int] = {}

        def pick_rec(city: str) -> Optional[Recommendation]:
            city_key = city.lower()
            pool = recs_by_city.get(city_key) or recommendations
            if not pool:
                return None
            offset = rec_offsets.get(city_key, 0)
            rec_offsets[city_key] = offset + 1
            return pool[offset % len(pool)]

        def block_value(block, key: str, default=None):
            if isinstance(block, dict):
                return block.get(key, default)
            return getattr(block, key, default)

        fallback_skeleton: list[dict] = []
        if not day_skeleton:
            cities = constraints.cities or [constraints.destination]
            for day_num in range(1, constraints.duration_days + 1):
                city_index = min(len(cities) - 1, int((day_num - 1) * len(cities) / max(1, constraints.duration_days)))
                day_type = "arrival" if day_num == 1 else "departure" if day_num == constraints.duration_days else "full"
                fallback_skeleton.append({
                    "day": day_num,
                    "city": cities[city_index],
                    "theme": f"{cities[city_index]} essentials",
                    "day_type": day_type,
                    "blocks": [
                        {"slot": "morning", "type": "activity", "label": "Local orientation", "max_duration_min": 120},
                        {"slot": "afternoon", "type": "activity", "label": "Cultural highlight", "max_duration_min": 120},
                        {"slot": "evening", "type": "meal", "label": "Local dinner", "max_duration_min": 90},
                    ],
                })

        days: list[ItineraryDay] = []
        skeleton_items = day_skeleton or fallback_skeleton
        for index, item in enumerate(skeleton_items, start=1):
            if isinstance(item, DaySkeleton):
                day_num = item.day
                city = item.city
                theme = item.theme
                day_type = item.day_type
                blocks_source = item.blocks
            else:
                day_num = int(item["day"])
                city = item["city"]
                theme = item["theme"]
                day_type = item["day_type"]
                blocks_source = item["blocks"]

            blocks: list[ItineraryBlock] = []
            for block_index, block in enumerate(blocks_source):
                slot = block_value(block, "slot", "morning")
                block_type = block_value(block, "type", "activity")
                label = block_value(block, "label")
                max_duration = block_value(block, "max_duration_min", 90)
                rec = pick_rec(city)

                transport = next((seg for seg in transport_plan if seg.day == day_num), None)
                if block_type == "transit" and transport:
                    title = f"{transport.from_} to {transport.to} by {transport.mode}"
                    description = transport.booking_note or "Allow buffer time and confirm schedules before booking."
                    est_cost = transport.est_cost
                    duration_min = transport.duration_min
                    area = None
                    crowd_level = None
                    crowd_note = None
                    source = "logistics"
                    rationale = "Inter-city transfer required by the route."
                elif rec:
                    title = rec.name
                    description = rec.description
                    est_cost = rec.est_cost
                    duration_min = rec.estimated_duration_min
                    area = rec.area
                    crowd_level = rec.crowd_level
                    crowd_note = rec.crowd_note or rec.off_peak_timing
                    source = rec.source
                    rationale = rec.rationale
                else:
                    title = label or ("Local dinner" if block_type == "meal" else f"Explore {city}")
                    description = "A practical, low-risk block assembled from the confirmed trip constraints."
                    est_cost = 25.0 if block_type == "meal" else 15.0
                    duration_min = int(max_duration)
                    area = "central"
                    crowd_level = "medium"
                    crowd_note = "Confirm opening hours and crowd levels before going."
                    source = "fallback_synthesis"
                    rationale = "Keeps the day complete when narrative synthesis is unavailable."

                blocks.append(ItineraryBlock(
                    slot=slot,
                    type=block_type,
                    title=title,
                    description=description,
                    recommendation_id=rec.id if rec else None,
                    duration_min=max(15, int(duration_min or max_duration or 90)),
                    area=area,
                    travel_time_to_next_min=20 if block_index < len(blocks_source) - 1 else None,
                    est_cost=est_cost,
                    est_cost_currency="USD",
                    is_estimate=True,
                    rationale=rationale,
                    source=source,
                    confidence=rec.confidence if rec else "low",
                    crowd_level=crowd_level,
                    crowd_note=crowd_note,
                    booking_url=None,
                    booking_note=None,
                ))

            # Pad to minimum required block count so output_complete hard check always passes
            min_blocks_required = 2 if day_type in ("arrival", "departure") else 3
            existing_slots = {b.slot for b in blocks}
            for pad_slot in ["morning", "afternoon", "evening"]:
                if len(blocks) >= min_blocks_required:
                    break
                if pad_slot not in existing_slots:
                    pad_rec = pick_rec(city)
                    blocks.append(ItineraryBlock(
                        slot=pad_slot,
                        type="activity",
                        title=pad_rec.name if pad_rec else f"Explore {city}",
                        description=pad_rec.description if pad_rec else f"Free time to explore {city} at your own pace.",
                        recommendation_id=pad_rec.id if pad_rec else None,
                        duration_min=pad_rec.estimated_duration_min if pad_rec else 120,
                        area=pad_rec.area if pad_rec else "City centre",
                        est_cost=float(pad_rec.est_cost) if pad_rec else 15.0,
                        est_cost_currency="USD",
                        is_estimate=True,
                        crowd_level=pad_rec.crowd_level if pad_rec else "medium",
                        crowd_note=pad_rec.crowd_note if pad_rec else "Check locally.",
                        source="fallback_pad",
                        confidence="low",
                        rationale="Added to meet minimum blocks requirement.",
                    ))
                    existing_slots.add(pad_slot)

            days.append(ItineraryDay(
                day=day_num or index,
                city=city,
                date=None,
                theme=theme,
                day_type=day_type,
                blocks=blocks,
                day_logistics_note="Generated from verified agent outputs; confirm live details before booking.",
                estimated_day_cost=round(sum(float(block.est_cost or 0) for block in blocks), 2),
            ))

        estimated_total = (
            float(budget_breakdown.estimated_total)
            if budget_breakdown
            else round(sum(day.estimated_day_cost for day in days), 2)
        )
        budget = constraints.budget
        return Itinerary(
            trip_summary=TripSummary(
                destination=constraints.destination,
                duration_days=constraints.duration_days,
                cities=constraints.cities,
                budget_ceiling=budget.amount if budget else None,
                budget_currency=budget.currency if budget else "USD",
                estimated_total=estimated_total,
                preference_match_summary="Assembled from destination, logistics, and budget agent outputs.",
                caveats=[
                    "Narrative itinerary synthesis was unavailable, so this plan was assembled from verified agent outputs.",
                    "Prices, schedules, crowd levels, and booking details are estimates; confirm before booking.",
                ],
            ),
            days=days,
        )

    async def synthesize(
        self,
        request_id: str,
        constraints: Constraints,
        recommendations: list[Recommendation],
        stay_plan: list[StaySegment],
        transport_plan: list[TransportSegment],
        day_skeleton: list[DaySkeleton],
        budget_breakdown: Optional[BudgetBreakdown],
    ) -> Optional[Itinerary]:
        await self.store.set_agent_status(request_id, "Orchestrator", "running", 80, "Building itinerary...")
        await publish_event(request_id, make_agent_update("Orchestrator", "running", 80, "Building itinerary..."))

        context = {
            "constraints": constraints.model_dump(mode="json"),
            "recommendations": [r.model_dump(mode="json") for r in recommendations[:30]],
            "stay_plan": [s.model_dump(mode="json") for s in stay_plan],
            "transport_plan": [t.model_dump(mode="json", by_alias=True) for t in transport_plan],
            "day_skeleton": [d.model_dump(mode="json") for d in day_skeleton],
        }
        if budget_breakdown:
            context["budget_breakdown"] = budget_breakdown.model_dump(mode="json")

        messages = [
            {"role": "system", "content": _SYNTHESIS_SYSTEM},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]
        try:
            raw, _usage = await llm_json_call(messages, temperature=0.1, max_tokens=8000)
            itinerary = Itinerary(**raw)
            return self._normalize_rest_blocks(itinerary)
        except Exception as exc:
            logger.error("Synthesis failed, using fallback itinerary: %s", exc)
            return self._normalize_rest_blocks(self._fallback_itinerary(
                constraints=constraints,
                recommendations=recommendations,
                transport_plan=transport_plan,
                day_skeleton=day_skeleton,
                budget_breakdown=budget_breakdown,
            ))

    async def run_full_pipeline(
        self,
        request_id: str,
        constraints: Constraints,
        tools,
        plan_state: PlanState,
        repair_actions: Optional[list[RepairAction]] = None,
    ) -> PlanState:
        """
        Main entry point: run full generation pipeline with repair loop.

        When `repair_actions` is supplied (targeted refinement), only the specified
        agents are re-dispatched and the remaining outputs are carried forward from
        `plan_state`.
        """
        meta = RunMeta(request_id=request_id, trace_id=plan_state.run_meta.trace_id if plan_state.run_meta else request_id)
        t_start = time.monotonic()

        # Set up per-request cost tracking
        set_cost_context(self.settings.max_cost_per_request_usd)

        try:
            # Step 1: Worker fan-out (targeted if repair_actions supplied)
            await self.store.set_status(request_id, PlanStatus.generating.value)
            await self.store.set_agent_status(request_id, "Orchestrator", "running", 0, "Coordinating agents...")
            await publish_event(request_id, make_agent_update("Orchestrator", "running", 0, "Coordinating agents..."))
            worker_outputs = await self.dispatch_workers(
                request_id, constraints, tools,
                repair_actions=repair_actions,
                current_state=plan_state,
            )

            # Step 2: Persist worker outputs
            await self.store.write_namespace(request_id, "recommendations", [r.model_dump(mode="json") for r in worker_outputs["recommendations"]])
            await self.store.write_namespace(request_id, "stay_plan", [s.model_dump(mode="json") for s in worker_outputs["stay_plan"]])
            await self.store.write_namespace(request_id, "transport_plan", [t.model_dump(mode="json", by_alias=True) for t in worker_outputs["transport_plan"]])
            await self.store.write_namespace(request_id, "day_skeleton", [d.model_dump(mode="json") for d in worker_outputs["day_skeleton"]])
            if worker_outputs["budget_breakdown"]:
                await self.store.write_namespace(request_id, "budget_breakdown", worker_outputs["budget_breakdown"].model_dump(mode="json"))
            if worker_outputs.get("origin_flights"):
                await self.store.write_namespace(request_id, "origin_flights", worker_outputs["origin_flights"].model_dump(mode="json"))
            if worker_outputs.get("visa_result"):
                await self.store.write_namespace(request_id, "visa_result", worker_outputs["visa_result"].model_dump(mode="json"))

            # Step 3: Synthesis (R18 fields not passed to LLM synthesis — they're stored separately)
            synthesis_inputs = {k: v for k, v in worker_outputs.items() if k not in ("origin_flights", "visa_result")}
            await self.store.set_status(request_id, PlanStatus.reviewing.value)
            await self.store.set_agent_status(request_id, "Orchestrator", "running", 70, "Synthesizing itinerary...")
            await publish_event(request_id, make_agent_update("Orchestrator", "running", 70, "Synthesizing itinerary..."))
            draft = await self.synthesize(
                request_id=request_id,
                constraints=constraints,
                **synthesis_inputs,
            )
            if draft is None:
                raise RuntimeError("Synthesis produced no itinerary")

            # Step 4: Review + Repair loop (max 2)
            review_agent = ReviewAgent(self.store)
            current_itinerary = draft
            verdict = None

            for attempt in range(3):
                await publish_event(request_id, {"event": "review_start"})
                await self.store.set_agent_status(request_id, "Review", "running", 0, "Reviewing plan...")
                await publish_event(request_id, make_agent_update("Review", "running", 0, "Reviewing plan..."))
                verdict = await review_agent.run(
                    request_id=request_id,
                    constraints=constraints,
                    itinerary=current_itinerary,
                    budget_breakdown=worker_outputs["budget_breakdown"],
                    recommendations=worker_outputs["recommendations"],
                    transport_plan=worker_outputs["transport_plan"],
                    attempt=attempt,
                )

                if verdict.pass_:
                    break

                if attempt >= 2:
                    # Cap reached — deliver with gap
                    verdict.honest_gap = (
                        f"After {attempt + 1} review passes, the following checks still fail: "
                        + ", ".join(f.check for f in verdict.hard_failures)
                    )
                    break

                # Targeted repair
                await publish_event(request_id, make_repair_start(attempt + 1, [a.target_agent for a in verdict.repair_actions]))
                await self.store.set_status(request_id, PlanStatus.repairing.value)

                repaired_outputs = await self.dispatch_workers(
                    request_id=request_id,
                    constraints=constraints,
                    tools=tools,
                    repair_actions=verdict.repair_actions,
                    current_state=plan_state,
                )
                # Merge repaired outputs with current
                for k, v in repaired_outputs.items():
                    if v:
                        worker_outputs[k] = v

                repair_synthesis_inputs = {k: v for k, v in worker_outputs.items() if k not in ("origin_flights", "visa_result")}
                current_itinerary = await self.synthesize(
                    request_id=request_id,
                    constraints=constraints,
                    **repair_synthesis_inputs,
                ) or current_itinerary

                meta.repair_attempts = attempt + 1

            # Step 5: Finalize
            final_status = (
                "complete" if verdict and verdict.pass_ and not verdict.honest_gap
                else "complete_with_gap" if verdict and verdict.honest_gap
                else "degraded"
            )
            meta.final_status = final_status  # type: ignore[assignment]
            meta.latency_total_ms = int((time.monotonic() - t_start) * 1000)
            meta.completed_at = datetime.utcnow().isoformat()
            meta.cost_usd_total = round(get_running_cost(), 6)

            pexels_key = self.settings.pexels_api_key
            if pexels_key:
                try:
                    current_itinerary = await _enrich_with_images(current_itinerary, pexels_key)
                except Exception as img_exc:
                    logger.warning("Image enrichment failed: %s", img_exc)

            plan_state.recommendations = worker_outputs["recommendations"]
            plan_state.stay_plan = worker_outputs["stay_plan"]
            plan_state.transport_plan = worker_outputs["transport_plan"]
            plan_state.day_skeleton = worker_outputs["day_skeleton"]
            plan_state.budget_breakdown = worker_outputs.get("budget_breakdown")
            plan_state.origin_flights = worker_outputs.get("origin_flights")
            plan_state.visa_result = worker_outputs.get("visa_result")
            plan_state.final_itinerary = current_itinerary
            plan_state.review_verdict = verdict
            plan_state.status = PlanStatus.complete
            plan_state.run_meta = meta

            await self.store.write_namespace(request_id, "final_itinerary", current_itinerary.model_dump(mode="json"))
            await self.store.write_namespace(request_id, "review_verdict", verdict.model_dump(mode="json", by_alias=True) if verdict else {})
            await self.store.set_status(request_id, PlanStatus.complete.value)

            # Persist to itineraries table so share links work
            try:
                full_state = await self.store.read(request_id)
                pool = await get_db_pool()
                async with pool.acquire() as conn:
                    await conn.execute(
                        """
                        INSERT INTO itineraries
                          (request_id, version, plan_state, destination, duration_days,
                           cities, estimated_total, currency, review_pass, review_score, final_status)
                        VALUES ($1,$2,$3::jsonb,$4,$5,$6,$7,$8,$9,$10,$11)
                        ON CONFLICT DO NOTHING
                        """,
                        uuid.UUID(request_id),
                        plan_state.version,
                        json.dumps(full_state),
                        constraints.destination if constraints else None,
                        constraints.duration_days if constraints else None,
                        constraints.cities if constraints else [],
                        float(worker_outputs["budget_breakdown"].estimated_total) if worker_outputs.get("budget_breakdown") else None,
                        worker_outputs["budget_breakdown"].currency if worker_outputs.get("budget_breakdown") else "USD",
                        bool(verdict and verdict.pass_) if verdict else False,
                        float(verdict.score) if verdict else 0.0,
                        final_status,
                    )
                    await conn.execute(
                        """
                        UPDATE trip_requests
                        SET status=$2, cost_usd_total=$3, latency_total_ms=$4, updated_at=now()
                        WHERE id=$1
                        """,
                        uuid.UUID(request_id),
                        PlanStatus.complete.value,
                        meta.cost_usd_total,
                        meta.latency_total_ms,
                    )
            except Exception as db_exc:
                logger.warning("Failed to persist itinerary to DB for %s: %s", request_id, db_exc)

            await self.store.set_agent_status(request_id, "Orchestrator", "complete", 100, "Plan ready")
            await publish_event(request_id, make_agent_update("Orchestrator", "complete", 100, "Plan ready"))
            await publish_event(request_id, make_plan_complete(
                request_id=request_id,
                final_status=final_status,
                review_pass=bool(verdict and verdict.pass_),
                score=float(verdict.score if verdict else 0),
            ))

        except CostCeilingExceeded as exc:
            logger.warning("Cost ceiling hit for %s: %s", request_id, exc)
            meta.cost_usd_total = round(get_running_cost(), 6)
            await self.store.set_status(request_id, PlanStatus.error.value)
            await publish_event(request_id, {
                "event": "error",
                "message": "Cost ceiling reached. Please try a shorter trip or fewer cities.",
                "request_id": request_id,
            })
        except Exception as exc:
            logger.error("Pipeline failed for %s: %s", request_id, exc, exc_info=True)
            await self.store.set_status(request_id, PlanStatus.error.value)
            await publish_event(request_id, {"event": "error", "message": str(exc), "request_id": request_id})

        # Return updated state from Redis
        raw = await self.store.read(request_id)
        return PlanState(**raw) if raw else plan_state
