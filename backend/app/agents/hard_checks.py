"""
Hard checks — all implemented in code, never delegated to an LLM.
These are the non-negotiable correctness constraints that the Review agent
runs first before any soft (LLM-as-judge) evaluation.
"""

from dataclasses import dataclass, field
from typing import Optional

from app.models.plan_state import (
    BudgetBreakdown,
    Constraints,
    HardChecks,
    HardFailure,
    Itinerary,
    TransportSegment,
)


@dataclass
class HardCheckResults:
    checks: HardChecks = field(default_factory=HardChecks)
    hard_failures: list[HardFailure] = field(default_factory=list)

    @property
    def all_pass(self) -> bool:
        return (
            self.checks.duration_ok
            and self.checks.cities_ok
            and self.checks.budget_ok
            and self.checks.intercity_transport_ok
            and self.checks.output_complete
        )


def check_duration(itinerary: Itinerary, constraints: Constraints) -> tuple[bool, Optional[HardFailure]]:
    actual = len(itinerary.days)
    expected = constraints.duration_days
    if actual == expected:
        return True, None
    return False, HardFailure(
        check="duration_ok",
        expected=f"{expected} days",
        actual=f"{actual} days",
    )


def check_cities(itinerary: Itinerary, constraints: Constraints) -> tuple[bool, Optional[HardFailure]]:
    cities_in_itinerary = {day.city.lower() for day in itinerary.days}
    destination_lower = (constraints.destination or "").lower()
    missing = []
    for c in constraints.cities:
        c_lower = c.lower()
        if c_lower in cities_in_itinerary:
            continue
        # If the constraint city is the destination name itself (user said "Japan" not "Tokyo"),
        # and the itinerary has real cities, treat as passing — the orchestrator expanded it correctly.
        if c_lower == destination_lower and cities_in_itinerary:
            continue
        missing.append(c)
    if not missing:
        return True, None
    return False, HardFailure(
        check="cities_ok",
        expected=f"All cities present: {constraints.cities}",
        actual=f"Missing: {missing}",
    )


def check_budget(
    budget: Optional[BudgetBreakdown],
    constraints: Constraints,
) -> tuple[bool, Optional[HardFailure]]:
    if constraints.budget is None or budget is None:
        return True, None  # No budget constraint to check
    ceiling = constraints.budget.amount
    total = budget.estimated_total
    if total <= ceiling:
        return True, None
    return False, HardFailure(
        check="budget_ok",
        expected=f"estimated_total <= {ceiling} {constraints.budget.currency}",
        actual=f"estimated_total = {total} {budget.currency}",
    )


def check_intercity_transport(
    itinerary: Itinerary,
    transport_plan: list[TransportSegment],
) -> tuple[bool, Optional[HardFailure]]:
    # Find all consecutive different-city pairs
    missing_legs: list[str] = []
    for i in range(len(itinerary.days) - 1):
        city_a = itinerary.days[i].city.lower()
        city_b = itinerary.days[i + 1].city.lower()
        if city_a == city_b:
            continue
        # Check if a transport segment covers this pair (either direction)
        covered = any(
            (seg.from_.lower() == city_a and seg.to.lower() == city_b)
            or (seg.from_.lower() == city_b and seg.to.lower() == city_a)
            for seg in transport_plan
        )
        if not covered:
            missing_legs.append(f"{itinerary.days[i].city} → {itinerary.days[i+1].city}")
    if not missing_legs:
        return True, None
    return False, HardFailure(
        check="intercity_transport_ok",
        expected="Transport segment for every city transition",
        actual=f"Missing segments: {missing_legs}",
    )


def check_output_completeness(itinerary: Itinerary) -> tuple[bool, Optional[HardFailure]]:
    incomplete_days: list[int] = []
    for day in itinerary.days:
        # Arrival days need at least 2 meaningful blocks; full days need 3
        min_blocks = 2 if day.day_type in ("arrival", "departure") else 3
        meaningful = [b for b in day.blocks if b.type not in ("rest",)]
        if len(meaningful) < min_blocks:
            incomplete_days.append(day.day)
    if not incomplete_days:
        return True, None
    return False, HardFailure(
        check="output_complete",
        expected="Each day has ≥ 3 meaningful blocks (≥ 2 on arrival/departure days)",
        actual=f"Days with insufficient blocks: {incomplete_days}",
    )


def check_budget_arithmetic(budget: BudgetBreakdown) -> tuple[bool, Optional[HardFailure]]:
    computed = budget.stay + budget.transport + budget.food + budget.activities + budget.buffer
    actual = budget.estimated_total
    if abs(computed - actual) <= 0.02:
        return True, None
    return False, HardFailure(
        check="budget_arithmetic",
        expected=f"sum(line_items) == estimated_total ({computed:.2f})",
        actual=f"estimated_total = {actual:.2f}",
    )


def run_hard_checks(
    itinerary: Itinerary,
    budget: Optional[BudgetBreakdown],
    constraints: Constraints,
    transport_plan: list[TransportSegment],
) -> HardCheckResults:
    results = HardCheckResults()

    ok, failure = check_duration(itinerary, constraints)
    results.checks.duration_ok = ok
    if failure:
        results.hard_failures.append(failure)

    ok, failure = check_cities(itinerary, constraints)
    results.checks.cities_ok = ok
    if failure:
        results.hard_failures.append(failure)

    ok, failure = check_budget(budget, constraints)
    results.checks.budget_ok = ok
    if failure:
        results.hard_failures.append(failure)

    ok, failure = check_intercity_transport(itinerary, transport_plan)
    results.checks.intercity_transport_ok = ok
    if failure:
        results.hard_failures.append(failure)

    ok, failure = check_output_completeness(itinerary)
    results.checks.output_complete = ok
    if failure:
        results.hard_failures.append(failure)

    return results
