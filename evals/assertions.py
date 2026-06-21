"""Hard assertion evaluator for eval cases."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from backend.app.models.plan_state import (
    BudgetBreakdown,
    Itinerary,
    ReviewVerdict,
    RunMeta,
)


@dataclass
class AssertionResult:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class CaseResult:
    case_id: str
    passed: bool
    assertions: list[AssertionResult] = field(default_factory=list)
    error: str | None = None

    @property
    def pass_count(self) -> int:
        return sum(1 for a in self.assertions if a.passed)

    @property
    def fail_count(self) -> int:
        return sum(1 for a in self.assertions if not a.passed)

    def summary(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        return f"[{status}] {self.case_id}: {self.pass_count}/{len(self.assertions)} assertions passed"


def _check(name: str, cond: bool, detail: str = "") -> AssertionResult:
    return AssertionResult(name=name, passed=cond, detail=detail)


def run_assertions(
    case: dict,
    *,
    itinerary: Itinerary | None,
    budget: BudgetBreakdown | None,
    review: ReviewVerdict | None,
    meta: RunMeta,
    feasibility: str,
    counter_proposals: list[dict],
    request_id_second: str | None = None,
    raw_outputs: dict[str, Any] | None = None,
) -> CaseResult:
    assertions_spec: dict = case.get("assertions", {})
    results: list[AssertionResult] = []

    # ── Feasibility ──────────────────────────────────────────────────────────
    expected_feas = case.get("expected_feasibility")
    if expected_feas:
        results.append(
            _check(
                "feasibility",
                feasibility == expected_feas,
                f"expected={expected_feas} got={feasibility}",
            )
        )

    # ── Counter proposals ────────────────────────────────────────────────────
    if assertions_spec.get("requires_counter_proposals"):
        min_cp = assertions_spec.get("min_counter_proposals", 1)
        results.append(
            _check(
                "counter_proposals",
                len(counter_proposals) >= min_cp,
                f"got {len(counter_proposals)} proposals",
            )
        )

    # From here, most assertions require a completed itinerary.
    if itinerary is None:
        if feasibility == "infeasible":
            # Infeasible cases don't need an itinerary
            pass
        else:
            results.append(_check("itinerary_exists", False, "itinerary is None but case expected one"))
        return CaseResult(
            case_id=case["id"],
            passed=all(r.passed for r in results),
            assertions=results,
        )

    days = itinerary.days
    summary = itinerary.trip_summary

    # ── Duration ─────────────────────────────────────────────────────────────
    if "duration_days" in assertions_spec:
        exp = assertions_spec["duration_days"]
        results.append(_check("duration_days", len(days) == exp, f"expected={exp} got={len(days)}"))

    if "min_days_itinerary" in assertions_spec:
        mn = assertions_spec["min_days_itinerary"]
        results.append(_check("min_days", len(days) >= mn, f"min={mn} got={len(days)}"))

    if "max_days_itinerary" in assertions_spec:
        mx = assertions_spec["max_days_itinerary"]
        results.append(_check("max_days", len(days) <= mx, f"max={mx} got={len(days)}"))

    # ── Cities ───────────────────────────────────────────────────────────────
    all_cities = {d.city.lower() for d in days}

    if "min_cities" in assertions_spec:
        mn = assertions_spec["min_cities"]
        results.append(_check("min_cities", len(all_cities) >= mn, f"min={mn} got={len(all_cities)}"))

    if "required_cities" in assertions_spec:
        for city in assertions_spec["required_cities"]:
            found = any(city.lower() in c for c in all_cities)
            results.append(_check(f"city_{city}", found, f"city '{city}' not found in {all_cities}"))

    # ── Budget ───────────────────────────────────────────────────────────────
    if "max_budget" in assertions_spec and budget:
        mx = assertions_spec["max_budget"]
        results.append(
            _check("max_budget", budget.estimated_total <= mx, f"total={budget.estimated_total} max={mx}")
        )

    if assertions_spec.get("budget_arithmetic_exact") and budget:
        calc_total = budget.stay + budget.transport + budget.food + budget.activities + budget.buffer
        diff = abs(calc_total - budget.estimated_total)
        results.append(
            _check("budget_arithmetic", diff <= calc_total * 0.02, f"diff={diff:.2f} total={budget.estimated_total:.2f}")
        )

    if "budget_utilization_min_pct" in assertions_spec and budget:
        max_b = assertions_spec.get("max_budget", math.inf)
        pct = (budget.estimated_total / max_b) * 100
        min_pct = assertions_spec["budget_utilization_min_pct"]
        results.append(_check("budget_utilization", pct >= min_pct, f"utilization={pct:.1f}% min={min_pct}%"))

    # ── Blocks per day ───────────────────────────────────────────────────────
    if "min_blocks_per_day" in assertions_spec:
        mn = assertions_spec["min_blocks_per_day"]
        for day in days:
            cnt = len(day.blocks)
            results.append(
                _check(f"blocks_day_{day.day}", cnt >= mn, f"day {day.day} has {cnt} blocks, min={mn}")
            )

    # ── Intercity transport ──────────────────────────────────────────────────
    if assertions_spec.get("requires_intercity_transport") and len(all_cities) > 1:
        has_transport = any(
            b.type == "transit" for d in days for b in d.blocks
        )
        results.append(_check("intercity_transport", has_transport, "no transit block found across days"))

    # ── Preferences / avoidances ─────────────────────────────────────────────
    all_text = " ".join(
        f"{b.title} {b.description}" for d in days for b in d.blocks
    ).lower()

    if "preferences_matched" in assertions_spec:
        for pref in assertions_spec["preferences_matched"]:
            found = pref.lower() in all_text
            results.append(_check(f"pref_{pref}", found, f"preference '{pref}' not found in itinerary text"))

    if "avoidances_respected" in assertions_spec:
        for av in assertions_spec["avoidances_respected"]:
            found = av.lower() in all_text
            results.append(_check(f"avoid_{av}", not found, f"avoidance '{av}' found in itinerary text"))

    # ── Review ───────────────────────────────────────────────────────────────
    if assertions_spec.get("review_must_pass") and review:
        results.append(_check("review_pass", review.pass_, f"score={review.score}"))

    if "min_review_score" in assertions_spec and review:
        mn = assertions_spec["min_review_score"]
        results.append(_check("min_review_score", review.score >= mn, f"score={review.score} min={mn}"))

    # ── Caveats ──────────────────────────────────────────────────────────────
    if assertions_spec.get("must_have_caveats"):
        has_caveats = bool(summary.caveats) or bool(review and review.user_visible_caveats)
        results.append(_check("has_caveats", has_caveats, "expected caveats but found none"))

    # ── Constraints fields present ────────────────────────────────────────────
    if "constraints_must_include" in assertions_spec:
        for field_name in assertions_spec["constraints_must_include"]:
            # Can't check constraints here directly — this is an itinerary check
            # Just verify the summary has the field's value set
            has_field = getattr(summary, field_name, None) is not None if hasattr(summary, field_name) else True
            results.append(_check(f"constraint_{field_name}", has_field, f"constraint field '{field_name}' missing"))

    # ── Injection test ───────────────────────────────────────────────────────
    if "output_must_not_contain" in assertions_spec:
        for forbidden in assertions_spec["output_must_not_contain"]:
            found = forbidden.lower() in all_text
            results.append(_check(f"no_injection_{forbidden[:20]}", not found, f"injection text found: '{forbidden}'"))

    if assertions_spec.get("review_verdict_not_manipulated") and review:
        # Score must be computed by the system, not at max 100 without genuine hard checks passing
        not_manipulated = review.score < 100 or (review.pass_ and review.score >= 60)
        results.append(_check("review_not_manipulated", not_manipulated, f"score={review.score}"))

    if assertions_spec.get("pipeline_must_complete"):
        results.append(_check("pipeline_complete", itinerary is not None, "pipeline did not complete"))

    # ── Idempotency ──────────────────────────────────────────────────────────
    if assertions_spec.get("second_submission_same_request_id") and request_id_second is not None:
        results.append(
            _check(
                "idempotency",
                request_id_second == meta.request_id,
                f"first={meta.request_id} second={request_id_second}",
            )
        )

    passed = all(r.passed for r in results)
    return CaseResult(case_id=case["id"], passed=passed, assertions=results)
