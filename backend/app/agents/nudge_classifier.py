"""
NudgeClassifier — classifies a user refinement nudge into which agents need
to be re-dispatched and what repair instruction to send.

Returns NudgeIntent, a lightweight struct that PATCH /refine uses to drive
targeted re-dispatch rather than a full pipeline re-run.
"""
from __future__ import annotations

import json
import logging

from pydantic import BaseModel, Field

from app.models.plan_state import Constraints
from .llm_client import llm_json_call

logger = logging.getLogger(__name__)

_CLASSIFIER_SYSTEM = """You are the Voyager AI Nudge Classifier.

Given a user's refinement request ("nudge") and the current plan constraints, determine:
1. Which worker agents need to be re-dispatched.
2. Which specific days are affected (empty list = all days).
3. A targeted repair instruction for each affected agent.

Agents available: "Destination Research", "Logistics", "Budget"
- "Destination Research": changes to POIs, activities, restaurants, neighborhoods, crowd preferences
- "Logistics": changes to hotels, routes, transport, inter-city travel, accommodation areas, day order
- "Budget": changes to spend targets, cost tier, currency, budget reallocation

Rules:
- Only include agents that genuinely need new output. Do not blanket-include all agents.
- affected_days: list of day numbers (1-indexed) that need rebuilding. Empty = all days.
- repair_instruction: one sentence per affected agent telling it exactly what to change.
- If the nudge asks to change budget amount, also re-run Budget.
- If the nudge adds a new city, re-run all three agents.

Return ONLY valid JSON:
{
  "affected_agents": ["Destination Research" | "Logistics" | "Budget"],
  "affected_days": [int],
  "repair_instructions": {
    "Destination Research": "...",
    "Logistics": "...",
    "Budget": "..."
  },
  "summary": "one-sentence summary of what will change"
}
"""


class NudgeIntent(BaseModel):
    affected_agents: list[str] = Field(default_factory=list)
    affected_days: list[int] = Field(default_factory=list)
    repair_instructions: dict[str, str] = Field(default_factory=dict)
    summary: str = ""

    @property
    def is_full_replan(self) -> bool:
        return set(self.affected_agents) >= {"Destination Research", "Logistics", "Budget"}


# Agent name → RepairAction target_agent literal mapping
_VALID_AGENTS = {"Destination Research", "Logistics", "Budget"}


async def classify_nudge(
    nudge: str,
    constraints: Constraints,
    current_version: int = 1,
) -> NudgeIntent:
    """
    Classify a nudge into affected agents + repair instructions.
    Falls back to a full-replan NudgeIntent on LLM failure.
    """
    context = {
        "nudge": nudge,
        "constraints": constraints.model_dump(mode="json"),
        "current_version": current_version,
    }
    messages = [
        {"role": "system", "content": _CLASSIFIER_SYSTEM},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]
    try:
        raw, _usage = await llm_json_call(messages, temperature=0.0, max_tokens=512)

        if not isinstance(raw, dict):
            raise ValueError(f"Non-dict response: {type(raw)}")

        agents = [a for a in raw.get("affected_agents", []) if a in _VALID_AGENTS]
        if not agents:
            raise ValueError("No valid agents returned")

        return NudgeIntent(
            affected_agents=agents,
            affected_days=[int(d) for d in raw.get("affected_days", [])],
            repair_instructions={k: v for k, v in raw.get("repair_instructions", {}).items()
                                  if k in _VALID_AGENTS},
            summary=str(raw.get("summary", nudge[:80])),
        )

    except Exception as exc:
        logger.warning("NudgeClassifier failed (%s), defaulting to full replan", exc)
        # Safe fallback: replan everything
        return NudgeIntent(
            affected_agents=["Destination Research", "Logistics", "Budget"],
            affected_days=[],
            repair_instructions={
                "Destination Research": nudge,
                "Logistics": nudge,
                "Budget": nudge,
            },
            summary=f"Full replan requested: {nudge[:80]}",
        )
