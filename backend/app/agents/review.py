"""
ReviewAgent — verification gate.
Runs hard checks in code, then soft checks via LLM-as-judge.
Writes: review_verdict
"""

import json
import logging
from typing import Optional

from app.models.plan_state import (
    BudgetBreakdown,
    Constraints,
    Itinerary,
    Recommendation,
    RepairAction,
    ReviewVerdict,
    SoftScore,
    SoftScores,
    SoftWarning,
    TransportSegment,
)
from app.redis_client import PlanStateStore, publish_event
from app.sse.events import make_review_complete
from .hard_checks import run_hard_checks
from .llm_client import llm_json_call

logger = logging.getLogger(__name__)

_SOFT_CHECK_SYSTEM = """You are the Voyager AI Review Agent evaluating a travel itinerary.

Score each soft check from 0 (terrible) to 5 (excellent):

1. preference_alignment — Do activities match the stated preferences?
2. avoidance_handling — Are avoidances respected? High-crowd items avoided or flagged with off-peak timing?
3. travel_time_realism — Are day plans geographically sensible? No excessive backtracking? Transit times plausible?
4. sourcing_and_rationale — Do recommendations include rationale and source/confidence?
5. usability — Is the plan readable, actionable, and coherent?

For each check scoring < 3, generate a repair_action targeting the responsible agent.

Repair action routing:
- preference_alignment, avoidance_handling, sourcing_and_rationale → target: "Destination Research"
- travel_time_realism → target: "Logistics"
- budget issues → target: "Budget"
- day structure issues → target: "Orchestrator"

Also generate user_visible_caveats: 2-4 honest notes the user should know (estimates, crowd warnings, booking notes).

Return ONLY valid JSON:
{
  "soft_scores": {
    "preference_alignment": {"score": float, "reason": str},
    "avoidance_handling": {"score": float, "reason": str},
    "travel_time_realism": {"score": float, "reason": str},
    "sourcing_and_rationale": {"score": float, "reason": str},
    "usability": {"score": float, "reason": str}
  },
  "soft_warnings": [
    {"check": str, "issue": str}
  ],
  "repair_actions": [
    {"target_agent": str, "instruction": str, "priority": "critical|advisory"}
  ],
  "user_visible_caveats": [str]
}
"""


class ReviewAgent:
    def __init__(self, store: PlanStateStore):
        self.store = store

    async def run(
        self,
        request_id: str,
        constraints: Constraints,
        itinerary: Itinerary,
        budget_breakdown: Optional[BudgetBreakdown],
        recommendations: list[Recommendation],
        transport_plan: list[TransportSegment],
        attempt: int = 0,
    ) -> ReviewVerdict:
        from app.config import get_settings
        settings = get_settings()

        await self.store.set_agent_status(request_id, "Review", "running", 10, "Running hard checks...")

        # Step 1: Hard checks in code
        hard_results = run_hard_checks(
            itinerary=itinerary,
            budget=budget_breakdown,
            constraints=constraints,
            transport_plan=transport_plan,
        )

        verdict = ReviewVerdict(
            **{"pass": hard_results.all_pass},
            repair_attempt=attempt,
            checks=hard_results.checks,
            hard_failures=hard_results.hard_failures,
        )

        # Orchestrator double-check: if hard checks pass but verdict would be wrong, enforce fail
        if not hard_results.all_pass:
            # Don't bother with soft checks if hard checks fail
            verdict.repair_actions = self._generate_repair_actions_from_hard_failures(hard_results.hard_failures)
            verdict.user_visible_caveats = ["Some itinerary requirements could not be fully met. See review notes."]
            verdict.score = 0
            await self.store.set_agent_status(request_id, "Review", "error", 100, f"Hard checks failed: {len(hard_results.hard_failures)} issues")
            await publish_event(request_id, make_review_complete(False, 0, True, [f.check for f in hard_results.hard_failures]))
            return verdict

        # Step 2: Soft checks via LLM-as-judge
        await self.store.set_agent_status(request_id, "Review", "running", 50, "Running quality checks...")

        context = {
            "constraints": constraints.model_dump(mode="json"),
            "itinerary": itinerary.model_dump(mode="json"),
            "budget_summary": budget_breakdown.model_dump(mode="json") if budget_breakdown else None,
        }

        try:
            messages = [
                {"role": "system", "content": _SOFT_CHECK_SYSTEM},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ]
            raw, _usage = await llm_json_call(
                messages,
                model=settings.groq_model_frontier,
                temperature=0.0,
                max_tokens=2000,
            )

            soft_scores_raw = raw.get("soft_scores", {})
            soft_scores = SoftScores(
                preference_alignment=SoftScore(**soft_scores_raw.get("preference_alignment", {"score": 3, "reason": "Not evaluated"})),
                avoidance_handling=SoftScore(**soft_scores_raw.get("avoidance_handling", {"score": 3, "reason": "Not evaluated"})),
                travel_time_realism=SoftScore(**soft_scores_raw.get("travel_time_realism", {"score": 3, "reason": "Not evaluated"})),
                sourcing_and_rationale=SoftScore(**soft_scores_raw.get("sourcing_and_rationale", {"score": 3, "reason": "Not evaluated"})),
                usability=SoftScore(**soft_scores_raw.get("usability", {"score": 3, "reason": "Not evaluated"})),
            )

            soft_warnings = [SoftWarning(**w) for w in raw.get("soft_warnings", [])]
            repair_actions = [RepairAction(**a) for a in raw.get("repair_actions", [])]
            user_caveats = raw.get("user_visible_caveats", [])

            # Compute composite score (0-100)
            # Hard checks: 60% weight; soft checks: 40%
            hard_score = 60.0  # All hard checks passed if we're here
            scores = [
                soft_scores.preference_alignment.score,
                soft_scores.avoidance_handling.score,
                soft_scores.travel_time_realism.score,
                soft_scores.sourcing_and_rationale.score,
                soft_scores.usability.score,
            ]
            avg_soft = sum(scores) / len(scores) if scores else 3.0
            soft_score = (avg_soft / 5.0) * 40.0
            composite_score = round(hard_score + soft_score, 1)

            # Fail if composite score < 60 even with all hard checks passing
            passes = composite_score >= 60

            verdict.soft_scores = soft_scores
            verdict.soft_warnings = soft_warnings
            verdict.repair_actions = repair_actions
            verdict.user_visible_caveats = user_caveats
            verdict.score = composite_score
            verdict.pass_ = passes

        except Exception as exc:
            logger.warning("Soft check LLM failed: %s — defaulting to pass with caveats", exc)
            verdict.pass_ = True
            verdict.score = 60.0
            verdict.user_visible_caveats = [
                "Quality evaluation was unavailable. Itinerary passed hard constraint checks.",
                "All prices are estimates — confirm before booking.",
            ]

        await self.store.set_agent_status(request_id, "Review", "complete", 100,
            f"{'Pass' if verdict.pass_ else 'Fail'} — score {verdict.score}")
        await publish_event(request_id, make_review_complete(
            verdict.pass_, verdict.score, not verdict.pass_,
            [f.check for f in verdict.hard_failures],
        ))

        return verdict

    def _generate_repair_actions_from_hard_failures(self, failures) -> list[RepairAction]:
        actions = []
        routing = {
            "duration_ok": ("Orchestrator", "Regenerate day structure to match the required duration"),
            "cities_ok": ("Orchestrator", "Ensure all requested cities appear in the itinerary"),
            "budget_ok": ("Budget", "Reduce estimated costs to fit within the budget ceiling"),
            "intercity_transport_ok": ("Logistics", "Add missing inter-city transport segments"),
            "output_complete": ("Orchestrator", "Ensure each day has at least 3 meaningful activity blocks"),
        }
        for failure in failures:
            if failure.check in routing:
                agent, instruction = routing[failure.check]
                actions.append(RepairAction(
                    target_agent=agent,
                    instruction=f"{instruction}. Issue: {failure.actual}",
                    priority="critical",
                ))
        return actions
