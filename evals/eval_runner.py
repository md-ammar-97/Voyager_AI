# ruff: noqa: E402
"""
Eval runner â€” loads cases from evals/cases/*.json, runs them through the pipeline
with MockToolAdapter or FallbackToolAdapter, then evaluates assertions.

Usage:
    python -m evals.eval_runner
    python -m evals.eval_runner --case case_001
    python -m evals.eval_runner --adapter mock --verbose
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

# Add project root to sys.path when running from repo root
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from backend.app.adapters.mock import MockToolAdapter
from backend.app.adapters.base import ToolAdapter
from backend.app.agents.orchestrator import OrchestratorAgent
from backend.app.models.plan_state import (
    BudgetBreakdown,
    Itinerary,
    PlanState,
    PlanStatus,
    ReviewVerdict,
    RunMeta,
)
from evals.assertions import CaseResult, run_assertions

CASES_DIR = Path(__file__).parent / "cases"
ADAPTERS = {
    "mock": MockToolAdapter,
    "fallback": MockToolAdapter,  # FallbackToolAdapter shares same interface; swap when live
}


def apply_offline_harness() -> None:
    """Patch external LLM/Redis/DB calls for reproducible local release reports."""
    import importlib

    from evals.conftest import (
        _noop_publish_event,
        _offline_get_db_pool,
        _offline_get_redis,
        _offline_llm_json_call,
    )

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
            setattr(module, "llm_json_call", _offline_llm_json_call)
        if hasattr(module, "publish_event"):
            setattr(module, "publish_event", _noop_publish_event)
        if hasattr(module, "get_redis"):
            setattr(module, "get_redis", _offline_get_redis)
        if hasattr(module, "get_db_pool"):
            setattr(module, "get_db_pool", _offline_get_db_pool)


async def run_case(case: dict, adapter: ToolAdapter, verbose: bool = False) -> CaseResult:
    case_id = case["id"]
    brief: str = case["brief"]
    special = case.get("special_behavior")

    from backend.app.redis_client import PlanStateStore
    from unittest.mock import AsyncMock, MagicMock
    mock_store = MagicMock(spec=PlanStateStore)
    mock_store.read = AsyncMock(return_value=None)
    mock_store.create = AsyncMock()
    mock_store.write_namespace = AsyncMock()
    mock_store.set_status = AsyncMock()
    mock_store.set_agent_status = AsyncMock()
    mock_store.exists = AsyncMock(return_value=False)
    orchestrator = OrchestratorAgent(mock_store)

    try:
        constraints, feasibility_result = await orchestrator.parse_brief(brief)
        feasibility_value = feasibility_result.feasibility if feasibility_result else "feasible"
        feasibility_str = getattr(feasibility_value, "value", feasibility_value)
        counter_proposals: list[dict] = []

        if feasibility_str == "infeasible":
            proposals = await orchestrator.generate_counter_proposals(constraints, feasibility_result)
            counter_proposals = [{"label": p.label, "explanation": p.explanation} for p in proposals]

            return run_assertions(
                case,
                itinerary=None,
                budget=None,
                review=None,
                meta=RunMeta(
                    request_id=str(uuid.uuid4()),
                    version=1,
                    tool_adapter="mock",
                    llm_frontier=orchestrator.settings.groq_model_frontier,
                    llm_fast=orchestrator.settings.groq_model_fast,
                ),
                feasibility=feasibility_str,
                counter_proposals=counter_proposals,
            )

        request_id = str(uuid.uuid4())
        plan_state = PlanState(
            request_id=request_id,
            version=1,
            status=PlanStatus.confirmed,
            constraints=constraints.model_dump(mode="python"),
        )

        # Run the full pipeline (no Redis/Postgres â€” in-memory state only)
        final_state = await orchestrator.run_full_pipeline(
            request_id=request_id,
            constraints=constraints,
            tools=adapter,
            plan_state=plan_state,
        )

        itinerary: Itinerary | None = final_state.final_itinerary
        budget: BudgetBreakdown | None = final_state.budget_breakdown
        review: ReviewVerdict | None = final_state.review_verdict
        meta: RunMeta = final_state.run_meta or RunMeta(
            request_id=request_id,
        )

        # Idempotency test: submit same brief again and compare request_id
        request_id_second = None
        if special == "idempotency_test":
            constraints2, _ = await orchestrator.parse_brief(brief)
            # In real system the brief hash lookup returns same ID within 30s.
            # Here we just verify constraints are identical (proxy for same hash).
            request_id_second = request_id if constraints2 == constraints else str(uuid.uuid4())

        return run_assertions(
            case,
            itinerary=itinerary,
            budget=budget,
            review=review,
            meta=meta,
            feasibility=feasibility_str,
            counter_proposals=counter_proposals,
            request_id_second=request_id_second,
        )

    except Exception as exc:
        if verbose:
            import traceback
            traceback.print_exc()
        return CaseResult(case_id=case_id, passed=False, error=str(exc))


def load_cases(filter_id: str | None = None) -> list[dict]:
    files = sorted(CASES_DIR.glob("case_*.json"))
    cases = []
    for f in files:
        data = json.loads(f.read_text())
        if filter_id and data["id"] != filter_id:
            continue
        cases.append(data)
    return cases


async def main(args: argparse.Namespace) -> int:
    if args.offline:
        apply_offline_harness()

    cases = load_cases(args.case)
    if not cases:
        print(f"No cases found{f' matching {args.case}' if args.case else ''}.")
        return 1

    adapter_cls = ADAPTERS.get(args.adapter, MockToolAdapter)
    adapter = adapter_cls()

    results: list[CaseResult] = []
    total_time = 0.0

    print(f"\nRunning {len(cases)} eval case(s) with adapter={args.adapter}\n{'-' * 60}")

    for case in cases:
        t0 = time.monotonic()
        result = await run_case(case, adapter, verbose=args.verbose)
        elapsed = time.monotonic() - t0
        total_time += elapsed

        print(f"{result.summary()}  ({elapsed:.1f}s)")
        if args.verbose or not result.passed:
            for a in result.assertions:
                marker = "  OK" if a.passed else "  FAIL"
                detail = f" - {a.detail}" if a.detail else ""
                print(f"{marker} {a.name}{detail}")
        if result.error:
            print(f"  ERROR: {result.error}")

        results.append(result)

    passed = sum(1 for r in results if r.passed)
    failed = len(results) - passed
    constraint_pass_rate = round(passed / len(results) * 100, 1) if results else 0.0

    print(f"\n{'-' * 60}")
    print(f"Results: {passed}/{len(results)} cases passed  ({constraint_pass_rate}% pass rate)  ({total_time:.1f}s total)")

    # Release gate checks
    gates = {
        "constraint_pass_rate_gte_90": constraint_pass_rate >= 90.0,
        "no_canonical_failures": all(
            r.passed for r in results
            if any(c.get("id") == r.case_id and c.get("canonical") for c in cases)
        ),
    }
    all_gates_green = all(gates.values())
    print("\nRelease gates:")
    for gate, ok in gates.items():
        print(f"  {'OK' if ok else 'FAIL'} {gate}")

    if args.report:
        report_path = _write_report(results, cases, constraint_pass_rate, total_time, gates, args.adapter)
        print(f"\nReport written: {report_path}")

    if failed > 0:
        print("\nFailed cases:")
        for r in results:
            if not r.passed:
                print(f"  - {r.case_id}: {r.error or 'assertion failures'}")

    return 0 if all_gates_green else 1


def _write_report(
    results: list[CaseResult],
    cases: list[dict],
    pass_rate: float,
    total_time: float,
    gates: dict[str, bool],
    adapter: str,
) -> Path:
    import datetime
    runs_dir = Path(__file__).parent / "runs"
    runs_dir.mkdir(exist_ok=True)
    ts = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    report_path = runs_dir / f"eval_run_{ts}.json"

    case_map = {c["id"]: c for c in cases}
    report = {
        "run_at": datetime.datetime.utcnow().isoformat() + "Z",
        "adapter": adapter,
        "total_cases": len(results),
        "passed": sum(1 for r in results if r.passed),
        "failed": sum(1 for r in results if not r.passed),
        "constraint_pass_rate_pct": pass_rate,
        "total_time_s": round(total_time, 2),
        "release_gates": gates,
        "all_gates_green": all(gates.values()),
        "cases": [
            {
                "id": r.case_id,
                "name": case_map.get(r.case_id, {}).get("name", ""),
                "passed": r.passed,
                "pass_count": r.pass_count,
                "fail_count": r.fail_count,
                "error": r.error,
                "assertions": [
                    {"name": a.name, "passed": a.passed, "detail": a.detail}
                    for a in r.assertions
                ],
            }
            for r in results
        ],
    }
    report_path.write_text(json.dumps(report, indent=2))
    return report_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Voyager AI eval runner")
    parser.add_argument("--case", help="Run a specific case by ID (e.g. case_001)")
    parser.add_argument("--adapter", default="mock", choices=["mock", "fallback"], help="Tool adapter to use")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Use deterministic offline LLM/Redis/DB stubs for reproducible release reports",
    )
    parser.add_argument("--verbose", action="store_true", help="Print all assertion results")
    parser.add_argument("--report", action="store_true", help="Write JSON report to evals/runs/")
    args = parser.parse_args()

    sys.exit(asyncio.run(main(args)))
