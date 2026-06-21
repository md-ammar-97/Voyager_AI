"""
Typed SSE event shapes for the Voyager AI streaming endpoint.
All 9 base events + 2 delivery events (Phase 1).
"""

from typing import Literal, Optional, Union

from pydantic import BaseModel


class AgentUpdateEvent(BaseModel):
    event: Literal["agent_update"] = "agent_update"
    agent: str
    status: Literal["running", "complete", "error", "timeout"]
    pct: int = 0
    message: str = ""


class PartialDayEvent(BaseModel):
    event: Literal["partial_day"] = "partial_day"
    day: int
    city: str
    theme: str
    blocks: list[dict]


class BudgetTickEvent(BaseModel):
    event: Literal["budget_tick"] = "budget_tick"
    category: str
    amount: float
    currency: str = "USD"
    running_total: float = 0.0


class LogisticsStreamEvent(BaseModel):
    event: Literal["logistics_stream"] = "logistics_stream"
    from_: str
    to: str
    mode: str
    duration_min: int
    est_cost: float


class ReviewStartEvent(BaseModel):
    event: Literal["review_start"] = "review_start"


class ReviewCompleteEvent(BaseModel):
    event: Literal["review_complete"] = "review_complete"
    pass_: bool
    score: float
    repair_needed: bool
    hard_failures: list[str] = []


class RepairStartEvent(BaseModel):
    event: Literal["repair_start"] = "repair_start"
    attempt: int
    targeting: list[str]


class PlanCompleteEvent(BaseModel):
    event: Literal["plan_complete"] = "plan_complete"
    request_id: str
    final_status: str
    review_pass: bool
    score: float


class ErrorEvent(BaseModel):
    event: Literal["error"] = "error"
    message: str
    request_id: Optional[str] = None


# Phase 1 delivery events
class DeliveryRequestEvent(BaseModel):
    event: Literal["delivery_request"] = "delivery_request"
    delivery_id: str
    request_id: str
    channels: list[Literal["email", "telegram"]]
    status: Literal["queued"] = "queued"


class DeliveryConfirmedEvent(BaseModel):
    event: Literal["delivery_confirmed"] = "delivery_confirmed"
    delivery_id: str
    channels_delivered: list[Literal["email", "telegram"]]
    delivered_at: str


SSEEvent = Union[
    AgentUpdateEvent,
    PartialDayEvent,
    BudgetTickEvent,
    LogisticsStreamEvent,
    ReviewStartEvent,
    ReviewCompleteEvent,
    RepairStartEvent,
    PlanCompleteEvent,
    ErrorEvent,
    DeliveryRequestEvent,
    DeliveryConfirmedEvent,
]


# ── Factory helpers ───────────────────────────────────────────────────────────

def make_agent_update(agent: str, status: str, pct: int = 0, message: str = "") -> dict:
    return {"event": "agent_update", "agent": agent, "status": status, "pct": pct, "message": message}


def make_budget_tick(category: str, amount: float, currency: str = "USD", running_total: float = 0.0) -> dict:
    return {"event": "budget_tick", "category": category, "amount": amount, "currency": currency, "running_total": running_total}


def make_review_complete(pass_: bool, score: float, repair_needed: bool, hard_failures: list[str] = []) -> dict:
    return {"event": "review_complete", "pass": pass_, "score": score, "repair_needed": repair_needed, "hard_failures": hard_failures}


def make_repair_start(attempt: int, targeting: list[str]) -> dict:
    return {"event": "repair_start", "attempt": attempt, "targeting": targeting}


def make_plan_complete(request_id: str, final_status: str, review_pass: bool, score: float) -> dict:
    return {"event": "plan_complete", "request_id": request_id, "final_status": final_status, "review_pass": review_pass, "score": score}


def make_error(message: str, request_id: str | None = None) -> dict:
    return {"event": "error", "message": message, "request_id": request_id}
