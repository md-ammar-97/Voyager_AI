"""
Central data contracts for the Voyager AI multi-agent system.
All agents read from and write to these Pydantic-validated models.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ── Enums ─────────────────────────────────────────────────────────────────────

class RecommendationType(str, Enum):
    temple = "temple"
    shrine = "shrine"
    food = "food"
    restaurant = "restaurant"
    market = "market"
    neighborhood = "neighborhood"
    experience = "experience"
    museum = "museum"
    park = "park"
    accommodation_area = "accommodation_area"
    transport_hub = "transport_hub"
    viewpoint = "viewpoint"
    other = "other"


class TransportMode(str, Enum):
    shinkansen = "shinkansen"
    train = "train"
    subway = "subway"
    bus = "bus"
    ferry = "ferry"
    taxi = "taxi"
    flight = "flight"
    walk = "walk"
    other = "other"


class FinalStatus(str, Enum):
    complete = "complete"
    complete_with_gap = "complete_with_gap"
    degraded = "degraded"
    error = "error"
    impossible_brief = "impossible_brief"


# ── Constraints ───────────────────────────────────────────────────────────────

class Budget(BaseModel):
    amount: float = Field(..., gt=0)
    currency: str = Field(default="USD", max_length=3)


class DateRange(BaseModel):
    start: Optional[str] = None  # ISO 8601 date
    end: Optional[str] = None


class GroupMember(BaseModel):
    display_name: str
    role: Literal["owner", "editor", "viewer"] = "viewer"
    joined: bool = False


class OriginInfo(BaseModel):
    city: str
    country: str
    airport_iata: Optional[str] = None
    passport_nationality: Optional[str] = None  # ISO 3166-1 alpha-2


class Constraints(BaseModel):
    destination: str
    duration_days: int = Field(..., ge=1, le=365)
    cities: list[str] = Field(..., min_length=1)
    budget: Optional[Budget] = None
    preferences: list[str] = Field(default_factory=list)
    avoidances: list[str] = Field(default_factory=list)
    travelers: int = Field(default=1, ge=1)
    dates: Optional[DateRange] = None
    feasibility: Literal["feasible", "infeasible", "borderline"] = "feasible"
    feasibility_note: Optional[str] = None

    # Phase 2 extensions
    group_members: list[GroupMember] = Field(default_factory=list)
    locale: str = "en"
    origin: Optional[OriginInfo] = None
    include_flights: bool = False
    include_visa_check: bool = False

    @field_validator("cities")
    @classmethod
    def cities_non_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("At least one city is required")
        return [c.strip() for c in v if c.strip()]


class CounterProposal(BaseModel):
    adjusted_constraints: dict
    explanation: str
    label: str  # Short label for UI button, e.g. "Reduce to 3 days"


class FeasibilityResult(BaseModel):
    feasibility: Literal["feasible", "infeasible", "borderline"]
    feasibility_note: Optional[str] = None
    counter_proposals: list[CounterProposal] = Field(default_factory=list)


# ── Recommendation ────────────────────────────────────────────────────────────

class Recommendation(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    city: str
    type: RecommendationType
    name: str
    description: str

    lat: Optional[float] = None
    lng: Optional[float] = None

    preference_match: list[str] = Field(default_factory=list)
    avoidance_conflict: list[str] = Field(default_factory=list)

    crowd_level: Literal["low", "medium", "high"]
    crowd_note: Optional[str] = None
    off_peak_timing: Optional[str] = None

    priority: Literal["must_do", "nice_to_have"]
    estimated_duration_min: int = Field(default=90, ge=15)
    area: str

    est_cost: Optional[float] = None
    est_cost_currency: str = "USD"
    is_estimate: bool = True

    rationale: str
    source: str
    confidence: Literal["high", "medium", "low"]


# ── Stay segment ──────────────────────────────────────────────────────────────

class StaySegment(BaseModel):
    city: str
    nights: int = Field(..., ge=1)
    area: str
    area_rationale: str
    est_cost_per_night: float = Field(..., ge=0)
    est_cost_currency: str = "USD"
    est_total_stay_cost: float = Field(..., ge=0)
    is_estimate: bool = True
    confidence: Literal["high", "medium", "low"] = "medium"
    check_in_day: int
    check_out_day: int
    lat: Optional[float] = None
    lng: Optional[float] = None


# ── Transport segment ─────────────────────────────────────────────────────────

class TransportSegment(BaseModel):
    from_: str = Field(..., alias="from")
    to: str
    mode: TransportMode
    duration_min: int = Field(..., ge=1)
    est_cost: float = Field(..., ge=0)
    est_cost_currency: str = "USD"
    is_estimate: bool = True
    booking_note: Optional[str] = None
    day: int
    time_of_day: Literal["morning", "afternoon", "evening", "flexible"] = "flexible"

    model_config = {"populate_by_name": True}


# ── Day skeleton ──────────────────────────────────────────────────────────────

class SkeletonBlock(BaseModel):
    slot: Literal["morning", "afternoon", "evening"]
    type: Literal["activity", "transit", "rest", "meal", "accommodation"]
    label: Optional[str] = None
    max_duration_min: int = Field(default=180, ge=30)
    recommendation_id: Optional[str] = None


class DaySkeleton(BaseModel):
    day: int
    city: str
    theme: str
    day_type: Literal["arrival", "full", "transit", "departure", "flexible"]
    blocks: list[SkeletonBlock]
    area_cluster: Optional[str] = None


# ── Budget ────────────────────────────────────────────────────────────────────

class BudgetLineItem(BaseModel):
    category: Literal["stay", "transport", "food", "activities", "buffer"]
    label: str
    amount: float
    is_estimate: bool = True
    confidence: Literal["high", "medium", "low"] = "medium"


class BudgetFlag(BaseModel):
    category: Literal["stay", "transport", "food", "activities"]
    issue: str
    delta: float
    severity: Literal["warning", "critical"]


class BudgetAlternative(BaseModel):
    replaces_flag_index: int
    suggestion: str
    estimated_saving: float
    affects_agent: Literal["Logistics", "Destination Research"]
    repair_instruction: str


class BudgetBreakdown(BaseModel):
    stay: float = 0.0
    transport: float = 0.0
    food: float = 0.0
    activities: float = 0.0
    buffer: float = 0.0
    estimated_total: float = 0.0
    currency: str = "USD"

    within_budget: bool = True
    overage: float = 0.0
    budget_ceiling: Optional[float] = None

    is_estimate: bool = True
    confidence: Literal["high", "medium", "low"] = "medium"
    fx_rate_used: Optional[float] = None
    fx_rate_as_of: Optional[str] = None

    line_items: list[BudgetLineItem] = Field(default_factory=list)
    flags: list[BudgetFlag] = Field(default_factory=list)
    alternatives: list[BudgetAlternative] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_arithmetic(self) -> "BudgetBreakdown":
        expected = self.stay + self.transport + self.food + self.activities + self.buffer
        if abs(expected - self.estimated_total) > 0.01:
            self.estimated_total = round(expected, 2)
        return self


# ── Itinerary ─────────────────────────────────────────────────────────────────

class TripSummary(BaseModel):
    destination: str
    duration_days: int
    cities: list[str]
    budget_ceiling: Optional[float] = None
    budget_currency: str = "USD"
    estimated_total: float = 0.0
    preference_match_summary: str = ""
    caveats: list[str] = Field(default_factory=list)


class ItineraryBlock(BaseModel):
    slot: Literal["morning", "afternoon", "evening"]
    type: Literal["activity", "transit", "rest", "meal", "accommodation"]
    title: str
    description: str
    recommendation_id: Optional[str] = None
    duration_min: int = Field(default=90, ge=15)
    area: Optional[str] = None
    travel_time_to_next_min: Optional[int] = None
    est_cost: Optional[float] = None
    est_cost_currency: str = "USD"
    is_estimate: bool = True

    rationale: Optional[str] = None
    source: Optional[str] = None
    confidence: Optional[Literal["high", "medium", "low"]] = None

    crowd_level: Optional[Literal["low", "medium", "high"]] = None
    crowd_note: Optional[str] = None

    booking_url: Optional[str] = None
    booking_note: Optional[str] = None


class ItineraryDay(BaseModel):
    day: int
    city: str
    date: Optional[str] = None
    theme: str
    day_type: Literal["arrival", "full", "transit", "departure", "flexible"]
    blocks: list[ItineraryBlock]
    day_logistics_note: Optional[str] = None
    estimated_day_cost: float = 0.0
    image_url: Optional[str] = None


class Itinerary(BaseModel):
    trip_summary: TripSummary
    days: list[ItineraryDay]


# ── Review verdict ────────────────────────────────────────────────────────────

class SoftScore(BaseModel):
    score: float = Field(..., ge=0, le=5)
    reason: str


class HardFailure(BaseModel):
    check: str
    expected: str
    actual: str


class SoftWarning(BaseModel):
    check: str
    issue: str


class RepairAction(BaseModel):
    target_agent: Literal["Destination Research", "Logistics", "Budget", "Orchestrator"]
    instruction: str
    priority: Literal["critical", "advisory"]


class HardChecks(BaseModel):
    duration_ok: bool = True
    cities_ok: bool = True
    budget_ok: bool = True
    intercity_transport_ok: bool = True
    output_complete: bool = True


class SoftScores(BaseModel):
    preference_alignment: SoftScore = Field(default_factory=lambda: SoftScore(score=3, reason="Not yet evaluated"))
    avoidance_handling: SoftScore = Field(default_factory=lambda: SoftScore(score=3, reason="Not yet evaluated"))
    travel_time_realism: SoftScore = Field(default_factory=lambda: SoftScore(score=3, reason="Not yet evaluated"))
    sourcing_and_rationale: SoftScore = Field(default_factory=lambda: SoftScore(score=3, reason="Not yet evaluated"))
    usability: SoftScore = Field(default_factory=lambda: SoftScore(score=3, reason="Not yet evaluated"))


class ReviewVerdict(BaseModel):
    pass_: bool = Field(default=False, alias="pass")
    score: float = Field(default=0, ge=0, le=100)
    repair_attempt: int = Field(default=0, ge=0, le=2)

    checks: HardChecks = Field(default_factory=HardChecks)
    soft_scores: SoftScores = Field(default_factory=SoftScores)

    hard_failures: list[HardFailure] = Field(default_factory=list)
    soft_warnings: list[SoftWarning] = Field(default_factory=list)
    repair_actions: list[RepairAction] = Field(default_factory=list)

    honest_gap: Optional[str] = None
    user_visible_caveats: list[str] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


# ── RunMeta ───────────────────────────────────────────────────────────────────

class LatencyPerAgent(BaseModel):
    orchestrator_parse_ms: int = 0
    destination_ms: int = 0
    logistics_ms: int = 0
    budget_ms: int = 0
    review_ms: int = 0
    orchestrator_synthesis_ms: int = 0


class CostPerAgent(BaseModel):
    orchestrator: float = 0.0
    destination: float = 0.0
    logistics: float = 0.0
    budget: float = 0.0
    review: float = 0.0


class TokensForAgent(BaseModel):
    input: int = 0
    output: int = 0


class ToolCallLog(BaseModel):
    tool: str
    provider: str
    duration_ms: int
    status: Literal["success", "fallback", "error"]
    fallback_used: bool


class RunMeta(BaseModel):
    schema_version: str = "1.0"
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    request_id: str

    started_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    completed_at: Optional[str] = None
    latency_total_ms: Optional[int] = None
    latency_per_agent: LatencyPerAgent = Field(default_factory=LatencyPerAgent)

    cost_usd_total: float = 0.0
    cost_usd_per_agent: CostPerAgent = Field(default_factory=CostPerAgent)
    tokens_per_agent: dict[str, TokensForAgent] = Field(default_factory=dict)

    repair_attempts: int = 0
    tools_called: list[ToolCallLog] = Field(default_factory=list)
    fallbacks_used: list[str] = Field(default_factory=list)

    final_status: FinalStatus = FinalStatus.complete


# ── Delivery tracking ─────────────────────────────────────────────────────────

class DeliveryTracking(BaseModel):
    delivery_id: Optional[str] = None
    email: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    status: Optional[Literal["queued", "rendering", "sending", "delivered", "failed"]] = None
    requested_at: Optional[str] = None
    delivered_at: Optional[str] = None


# ── PlanState (top-level shared state) ───────────────────────────────────────

class PlanStatus(str, Enum):
    pending = "pending"
    parsing = "parsing"
    confirmed = "confirmed"
    generating = "generating"
    reviewing = "reviewing"
    repairing = "repairing"
    complete = "complete"
    error = "error"
    impossible_brief = "impossible_brief"


class FlightSegment(BaseModel):
    origin_iata: str
    destination_iata: str
    origin_city: str
    destination_city: str
    est_price_usd: Optional[float] = None
    typical_duration_min: Optional[int] = None
    travel_month: Optional[str] = None
    is_estimate: bool = True
    data_source: Literal["live", "cache", "fallback", "estimate"] = "estimate"
    notes: Optional[str] = None


class VisaResult(BaseModel):
    destination_country: str = ""
    passport_nationality: str = ""
    entry_type: Optional[str] = None  # visa_free|visa_on_arrival|e_visa|esta|eta|schengen_visa|visa_required|citizen|unknown
    entry_type_display: Optional[str] = None
    cost_usd: Optional[float] = None
    processing_days: Optional[int] = None
    processing_days_min: Optional[int] = None
    processing_days_max: Optional[int] = None
    official_embassy_url: Optional[str] = None
    data_source: str = "kb"
    caveat: Optional[str] = None


class InTripState(BaseModel):
    trip_mode: Literal["planning", "active", "archived"] = "planning"
    current_day: int = 1
    completed_days: list[int] = Field(default_factory=list)
    trip_started_at: Optional[str] = None


class PlanState(BaseModel):
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    version: int = 1
    user_id: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    status: PlanStatus = PlanStatus.pending

    constraints: Optional[Constraints] = None
    counter_proposals: list[CounterProposal] = Field(default_factory=list)

    recommendations: list[Recommendation] = Field(default_factory=list)
    stay_plan: list[StaySegment] = Field(default_factory=list)
    transport_plan: list[TransportSegment] = Field(default_factory=list)
    day_skeleton: list[DaySkeleton] = Field(default_factory=list)
    budget_breakdown: Optional[BudgetBreakdown] = None
    draft_itinerary: Optional[Itinerary] = None
    review_verdict: Optional[ReviewVerdict] = None
    final_itinerary: Optional[Itinerary] = None

    run_meta: Optional[RunMeta] = None
    delivery: Optional[DeliveryTracking] = None

    # Phase 2 extensions
    origin_flights: Optional[FlightSegment] = None
    visa_result: Optional[VisaResult] = None
    in_trip: Optional[InTripState] = None
    locale: str = "en"
    api_key_id: Optional[str] = None

    def model_dump_json_safe(self) -> dict:
        return self.model_dump(mode="json", exclude_none=False)
