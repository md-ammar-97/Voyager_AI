// TypeScript equivalents of the backend Pydantic models
// Mirrors app/models/plan_state.py exactly

export type Feasibility = 'feasible' | 'infeasible' | 'borderline'
export type CrowdLevel = 'low' | 'medium' | 'high'
export type Priority = 'must_do' | 'nice_to_have'
export type Confidence = 'high' | 'medium' | 'low'
export type FinalStatus = 'complete' | 'complete_with_gap' | 'degraded' | 'error' | 'impossible_brief'
export type PlanStatus = 'pending' | 'parsing' | 'confirmed' | 'generating' | 'reviewing' | 'repairing' | 'complete' | 'error' | 'impossible_brief'
export type Slot = 'morning' | 'afternoon' | 'evening'
export type BlockType = 'activity' | 'transit' | 'rest' | 'meal' | 'accommodation'
export type DayType = 'arrival' | 'full' | 'transit' | 'departure' | 'flexible'

export interface Budget {
  amount: number
  currency: string
}

export interface DateRange {
  start: string | null
  end: string | null
}

export interface Constraints {
  destination: string
  duration_days: number
  cities: string[]
  budget: Budget | null
  preferences: string[]
  avoidances: string[]
  travelers: number
  dates: DateRange | null
  feasibility: Feasibility
  feasibility_note: string | null
}

export interface CounterProposal {
  label: string
  explanation: string
  adjusted_constraints: Partial<Constraints>
}

export interface Recommendation {
  id: string
  city: string
  type: string
  name: string
  description: string
  preference_match: string[]
  avoidance_conflict: string[]
  crowd_level: CrowdLevel
  crowd_note: string | null
  off_peak_timing: string | null
  priority: Priority
  estimated_duration_min: number
  area: string
  est_cost: number | null
  est_cost_currency: string
  is_estimate: boolean
  rationale: string
  source: string
  confidence: Confidence
}

export interface StaySegment {
  city: string
  nights: number
  area: string
  area_rationale: string
  est_cost_per_night: number
  est_cost_currency: string
  est_total_stay_cost: number
  is_estimate: boolean
  confidence: Confidence
  check_in_day: number
  check_out_day: number
}

export interface TransportSegment {
  from: string
  to: string
  mode: string
  duration_min: number
  est_cost: number
  est_cost_currency: string
  is_estimate: boolean
  booking_note: string | null
  day: number
  time_of_day: string
}

export interface BudgetLineItem {
  category: string
  label: string
  amount: number
  is_estimate: boolean
  confidence: Confidence
}

export interface BudgetFlag {
  category: string
  issue: string
  delta: number
  severity: 'warning' | 'critical'
}

export interface BudgetAlternative {
  replaces_flag_index: number
  suggestion: string
  estimated_saving: number
  affects_agent: string
  repair_instruction: string
}

export interface BudgetBreakdown {
  stay: number
  transport: number
  food: number
  activities: number
  buffer: number
  estimated_total: number
  currency: string
  within_budget: boolean
  overage: number
  budget_ceiling: number | null
  is_estimate: boolean
  confidence: Confidence
  line_items: BudgetLineItem[]
  flags: BudgetFlag[]
  alternatives: BudgetAlternative[]
}

export interface ItineraryBlock {
  slot: Slot
  type: BlockType
  title: string
  description: string
  recommendation_id: string | null
  duration_min: number
  area: string | null
  travel_time_to_next_min: number | null
  est_cost: number | null
  est_cost_currency: string
  is_estimate: boolean
  rationale: string | null
  source: string | null
  confidence: Confidence | null
  crowd_level: CrowdLevel | null
  crowd_note: string | null
  booking_url: string | null
  booking_note: string | null
}

export interface ItineraryDay {
  day: number
  city: string
  date: string | null
  theme: string
  day_type: DayType
  blocks: ItineraryBlock[]
  day_logistics_note: string | null
  estimated_day_cost: number
  image_url?: string | null
}

export interface TripSummary {
  destination: string
  duration_days: number
  cities: string[]
  budget_ceiling: number | null
  budget_currency: string
  estimated_total: number
  preference_match_summary: string
  caveats: string[]
}

export interface Itinerary {
  trip_summary: TripSummary
  days: ItineraryDay[]
}

export interface SoftScore {
  score: number
  reason: string
}

export interface ReviewVerdict {
  pass: boolean
  score: number
  repair_attempt: number
  checks: {
    duration_ok: boolean
    cities_ok: boolean
    budget_ok: boolean
    intercity_transport_ok: boolean
    output_complete: boolean
  }
  soft_scores: {
    preference_alignment: SoftScore
    avoidance_handling: SoftScore
    travel_time_realism: SoftScore
    sourcing_and_rationale: SoftScore
    usability: SoftScore
  }
  hard_failures: Array<{ check: string; expected: string; actual: string }>
  soft_warnings: Array<{ check: string; issue: string }>
  repair_actions: Array<{ target_agent: string; instruction: string; priority: string }>
  honest_gap: string | null
  user_visible_caveats: string[]
}

export interface FlightSegment {
  origin_iata: string
  destination_iata: string
  origin_city: string
  destination_city: string
  est_price_usd: number | null
  typical_duration_min: number | null
  travel_month: string | null
  is_estimate: boolean
  data_source: string
  notes: string | null
}

export interface VisaResult {
  destination_country: string
  passport_nationality: string
  entry_type: string | null
  entry_type_display: string | null
  cost_usd: number | null
  processing_days: number | null
  processing_days_min: number | null
  processing_days_max: number | null
  official_embassy_url: string | null
  data_source: string
  caveat: string | null
}

export interface PlanState {
  request_id: string
  version: number
  user_id: string | null
  created_at: string
  updated_at: string
  status: PlanStatus
  constraints: Constraints | null
  counter_proposals: CounterProposal[]
  recommendations: Recommendation[]
  stay_plan: StaySegment[]
  transport_plan: TransportSegment[]
  budget_breakdown: BudgetBreakdown | null
  draft_itinerary: Itinerary | null
  review_verdict: ReviewVerdict | null
  final_itinerary: Itinerary | null
  origin_flights: FlightSegment | null
  visa_result: VisaResult | null
}

// SSE event types
export type AgentName = 'Orchestrator' | 'Destination Research' | 'Logistics' | 'Budget' | 'Review'
export type AgentStatus = 'idle' | 'running' | 'complete' | 'error' | 'timeout'

export interface AgentState {
  name: AgentName
  status: AgentStatus
  pct: number
  message: string
}

export interface SSEAgentUpdateEvent {
  event: 'agent_update'
  agent: string
  status: string
  pct: number
  message: string
}

export interface SSEBudgetTickEvent {
  event: 'budget_tick'
  category: string
  amount: number
  currency: string
  running_total: number
}

export interface SSELogisticsEvent {
  event: 'logistics_stream'
  from: string
  to: string
  mode: string
  duration_min: number
  est_cost: number
}

export interface SSEPlanCompleteEvent {
  event: 'plan_complete'
  request_id: string
  final_status: string
  review_pass: boolean
  score: number
}

export interface SSEReviewCompleteEvent {
  event: 'review_complete'
  pass: boolean
  score: number
  repair_needed: boolean
  hard_failures: string[]
}

export interface SSERepairStartEvent {
  event: 'repair_start'
  attempt: number
  targeting: string[]
}

export interface SSEErrorEvent {
  event: 'error'
  message: string
  request_id?: string
}

export type SSEEvent =
  | SSEAgentUpdateEvent
  | SSEBudgetTickEvent
  | SSELogisticsEvent
  | SSEPlanCompleteEvent
  | SSEReviewCompleteEvent
  | SSERepairStartEvent
  | SSEErrorEvent
  | { event: 'state_snapshot'; data: PlanState }
  | { event: 'review_start' }
