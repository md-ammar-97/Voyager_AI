# ruff: noqa: E402
"""Run repeatable release latency/cost benchmarks.

The default mode is deterministic/offline so CI can enforce the release gates
without API keys or a running backend. A later live/staging benchmark can reuse
the same report schema with real provider credentials.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from backend.app.adapters.mock import MockToolAdapter
from backend.app.agents.orchestrator import OrchestratorAgent
from backend.app.models.plan_state import PlanState, PlanStatus
from backend.app.redis_client import PlanStateStore
from evals.eval_runner import apply_offline_harness


CANONICAL_BRIEF = (
    "Plan a 7-day trip to Japan. Tokyo and Kyoto. $3,000 budget. "
    "Love food and temples, hate crowds."
)


async def _run_once(brief: str) -> dict:
    mock_store = MagicMock(spec=PlanStateStore)
    mock_store.read = AsyncMock(return_value=None)
    mock_store.create = AsyncMock()
    mock_store.write_namespace = AsyncMock()
    mock_store.set_status = AsyncMock()
    mock_store.set_agent_status = AsyncMock()
    mock_store.exists = AsyncMock(return_value=False)

    orchestrator = OrchestratorAgent(mock_store)
    tools = MockToolAdapter()

    t0 = time.monotonic()
    constraints, feasibility = await orchestrator.parse_brief(brief)
    if constraints is None:
        raise RuntimeError(f"Canonical brief did not parse: {feasibility}")

    request_id = str(uuid.uuid4())
    plan_state = PlanState(
        request_id=request_id,
        version=1,
        status=PlanStatus.confirmed,
        constraints=constraints.model_dump(mode="python"),
    )
    final_state = await orchestrator.run_full_pipeline(
        request_id=request_id,
        constraints=constraints,
        tools=tools,
        plan_state=plan_state,
    )
    wall_ms = int((time.monotonic() - t0) * 1000)
    meta = final_state.run_meta
    return {
        "request_id": request_id,
        "status": final_state.status.value if hasattr(final_state.status, "value") else str(final_state.status),
        "wall_ms": wall_ms,
        "run_meta_latency_ms": meta.latency_total_ms if meta else None,
        "cost_usd": float(meta.cost_usd_total if meta else 0.0),
        "review_score": float(final_state.review_verdict.score) if final_state.review_verdict else None,
        "final_status": meta.final_status.value if meta and hasattr(meta.final_status, "value") else (
            str(meta.final_status) if meta and meta.final_status else None
        ),
    }


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = (len(ordered) - 1) * percentile
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


async def run_benchmark(args: argparse.Namespace) -> dict:
    if args.offline:
        apply_offline_harness()

    runs = []
    for index in range(args.runs):
        result = await _run_once(args.brief)
        result["run_number"] = index + 1
        runs.append(result)
        print(
            f"run {index + 1}/{args.runs}: "
            f"wall={result['wall_ms']}ms cost=${result['cost_usd']:.6f} status={result['status']}"
        )

    latencies = [float(run["wall_ms"]) for run in runs]
    costs = [float(run["cost_usd"]) for run in runs]
    p50_ms = _percentile(latencies, 0.50)
    p95_ms = _percentile(latencies, 0.95)
    median_cost = statistics.median(costs) if costs else 0.0

    gates = {
        "p50_latency_lt_60s": p50_ms < 60_000,
        "p95_latency_lt_120s": p95_ms < 120_000,
        "median_cost_lt_0_80_usd": median_cost < 0.80,
        "all_runs_completed": all(run["status"] == "complete" for run in runs),
    }
    report = {
        "run_at": datetime.now(UTC).isoformat(),
        "mode": "offline" if args.offline else "live",
        "brief": args.brief,
        "runs_requested": args.runs,
        "runs_completed": len(runs),
        "p50_latency_ms": round(p50_ms, 2),
        "p95_latency_ms": round(p95_ms, 2),
        "median_cost_usd": round(median_cost, 6),
        "mean_cost_usd": round(statistics.mean(costs), 6) if costs else 0.0,
        "release_gates": gates,
        "all_gates_green": all(gates.values()),
        "runs": runs,
    }
    return report


def _write_report(report: dict) -> Path:
    runs_dir = ROOT / "evals" / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = runs_dir / f"benchmark_{report['mode']}_{ts}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Voyager AI release benchmark")
    parser.add_argument("--runs", type=int, default=10, help="Number of benchmark runs")
    parser.add_argument("--brief", default=CANONICAL_BRIEF, help="Brief to benchmark")
    parser.add_argument("--offline", action="store_true", help="Use deterministic offline stubs")
    parser.add_argument("--report", action="store_true", help="Write JSON report to evals/runs")
    args = parser.parse_args()

    if args.runs < 1:
        parser.error("--runs must be >= 1")

    report = asyncio.run(run_benchmark(args))
    print("-" * 60)
    print(f"p50 latency: {report['p50_latency_ms']}ms")
    print(f"p95 latency: {report['p95_latency_ms']}ms")
    print(f"median cost: ${report['median_cost_usd']:.6f}")
    print("release gates:")
    for gate, ok in report["release_gates"].items():
        print(f"  {'OK' if ok else 'FAIL'} {gate}")

    if args.report:
        path = _write_report(report)
        print(f"report written: {path}")

    return 0 if report["all_gates_green"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
