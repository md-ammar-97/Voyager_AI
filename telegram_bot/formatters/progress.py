"""
Builds the MarkdownV2 live-progress message edited in-place during PLANNING state.

Message anatomy:
  🗾 *Planning your Japan trip\.\.\.*

  AGENTS
  ✅ Orchestrator — Parsing complete
  ⏳ Destination Research — Finding hidden gems\.\.\. \(75%\)
  ⬜ Budget — Waiting\.\.\.

  LIVE BUDGET
  Stay: ~\$240/night
"""

from __future__ import annotations

import re
from typing import Optional


def escape_mdv2(text: str) -> str:
    """Escape all MarkdownV2 special characters."""
    special = r"_*[]()~`>#+-=|{}.!"
    return re.sub(r'([' + re.escape(special) + r'])', r'\\\1', str(text))


_AGENT_NAMES = [
    "Orchestrator",
    "Destination Research",
    "Logistics",
    "Budget",
    "Review",
]

_STATUS_ICONS = {
    "pending": "⬜",
    "running": "⏳",
    "complete": "✅",
    "error": "❌",
    "repair": "⚠️",
}


def build_progress_message(
    destination: str,
    agent_states: dict[str, dict],
    budget_ticks: Optional[dict] = None,
    repair_info: Optional[str] = None,
) -> str:
    """Build the full MarkdownV2 progress message string."""
    dest_escaped = escape_mdv2(destination)
    lines: list[str] = [
        f"🌏 *Planning your {dest_escaped} trip\\.\\.\\.*",
        "",
        "*AGENTS*",
    ]

    for name in _AGENT_NAMES:
        info = agent_states.get(name, {})
        status = info.get("status", "pending")
        icon = _STATUS_ICONS.get(status, "⬜")
        msg = info.get("message", "")
        pct = info.get("progress", None)

        row = f"{icon} {escape_mdv2(name)}"
        if msg:
            row += f" — {escape_mdv2(msg)}"
        if pct is not None and status == "running":
            row += f" \\({escape_mdv2(str(pct))}%\\)"
        lines.append(row)

    if repair_info:
        lines.append(f"⚠️ {escape_mdv2(repair_info)}")

    if budget_ticks:
        lines.extend(["", "*LIVE BUDGET*"])
        for key, val in budget_ticks.items():
            lines.append(f"{escape_mdv2(key)}: {escape_mdv2(str(val))}")

    return "\n".join(lines)


def build_complete_message(destination: str, estimated_total: float) -> str:
    dest = escape_mdv2(destination)
    total = escape_mdv2(f"${estimated_total:.0f}")
    return (
        f"✅ *Plan ready\\!*\n\n"
        f"Your {dest} itinerary is complete\\.\n"
        f"Estimated total: *{total}*\n\n"
        f"Sending your itinerary now\\.\\.\\."
    )
