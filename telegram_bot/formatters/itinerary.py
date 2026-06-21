"""
MarkdownV2 itinerary formatter for Telegram delivery.

Rules:
- escape_mdv2() escapes all MarkdownV2 special chars
- 4000 char limit per message (safety margin under Telegram's 4096)
- Split at day/slot boundaries, never mid-sentence
- Message sequence:
    [1] Header + budget summary + review verdict
    [2-N] One or more days
    [N+1] Stay & transport
    [N+2] Caveats
- If > 20 messages: condense shorter days; summarise days 11+ in one message
"""

from __future__ import annotations

import re

MAX_MSG_LEN = 4000
MAX_MESSAGES = 20


def escape_mdv2(text: str) -> str:
    special = r"_*[]()~`>#+-=|{}.!"
    return re.sub(r'([' + re.escape(special) + r'])', r'\\\1', str(text))


# ── Section renderers ─────────────────────────────────────────────────────────

def render_header(itinerary: dict, review: dict) -> str:
    ts = itinerary.get("trip_summary", {})
    dest = escape_mdv2(ts.get("destination", "Your Trip"))
    days = escape_mdv2(str(ts.get("duration_days", "?")))
    cities = escape_mdv2(", ".join(ts.get("cities", [])))
    total = ts.get("estimated_total", 0)
    total_str = escape_mdv2(f"${total:.0f}")

    lines = [f"🌏 *{dest}*", f"{days}\\-day itinerary · {cities}", f"Est\\. Total: *{total_str}*"]

    if review.get("pass"):
        score = escape_mdv2(str(round(review.get("score", 0))))
        lines.append(f"✅ Plan Verified \\({score}/100\\)")

    budget = itinerary.get("budget_breakdown", {})
    if budget:
        lines.append("")
        lines.append("*BUDGET BREAKDOWN*")
        for cat, amount in budget.items():
            if cat == "total" or not isinstance(amount, (int, float)):
                continue
            lines.append(f"  {escape_mdv2(cat.capitalize())}: {escape_mdv2(f'${amount:.0f}')}")

    return "\n".join(lines)


def render_day(day: dict) -> str:
    lines = [
        f"━━ *Day {escape_mdv2(str(day.get('day', '?')))}* — {escape_mdv2(day.get('theme', ''))} ━━"
    ]
    for block in day.get("blocks", []):
        slot = escape_mdv2(block.get("slot", "").upper())
        title = escape_mdv2(block.get("title", ""))
        desc = escape_mdv2(block.get("description", ""))
        lines.append(f"\n*\\[{slot}\\]* {title}")
        lines.append(desc)
        if block.get("estimated_cost"):
            lines.append(escape_mdv2(f"~${block['estimated_cost']:.0f} est."))
        if block.get("crowd_tag"):
            tag_icons = {"busy": "🔴", "moderate": "🟡", "quiet": "🟢"}
            icon = tag_icons.get(block["crowd_tag"], "⚪")
            lines.append(f"{icon} {escape_mdv2(block['crowd_tag'].upper())}")
        if block.get("rationale"):
            lines.append(f"_Why: {escape_mdv2(block['rationale'])}_")
    return "\n".join(lines)


def render_stay_transport(itinerary: dict) -> str:
    items = itinerary.get("stay_and_transport", [])
    if not items:
        return ""
    lines = ["🏨 *STAY \\& TRANSPORT*"]
    for item in items:
        city = escape_mdv2(item.get("city", ""))
        area = escape_mdv2(item.get("hotel_area", ""))
        rate = item.get("nightly_rate")
        rate_str = escape_mdv2(f"~${rate:.0f}/night") if rate else ""
        lines.append(f"\n*{city}*{' — ' + area if area else ''} {rate_str}")
        if item.get("transport_to_next"):
            lines.append(f"→ {escape_mdv2(item['transport_to_next'])}")
    return "\n".join(lines)


def render_caveats(itinerary: dict) -> str:
    caveats = itinerary.get("caveats", [])
    lines = ["⚠️ *PLEASE NOTE*", "All prices are estimates and may vary\\."]
    for c in caveats:
        lines.append(f"• {escape_mdv2(c)}")
    lines.extend(["", "Type /start to plan another trip or send a nudge to refine this one\\."])
    return "\n".join(lines)


# ── Message splitter ──────────────────────────────────────────────────────────

def _split_if_needed(text: str, existing: list[str]) -> list[str]:
    """Split a section into ≤MAX_MSG_LEN chunks at newline boundaries."""
    if len(text) <= MAX_MSG_LEN:
        existing.append(text)
        return existing
    parts = text.split("\n")
    chunk = ""
    for line in parts:
        candidate = (chunk + "\n" + line).lstrip("\n") if chunk else line
        if len(candidate) > MAX_MSG_LEN:
            if chunk:
                existing.append(chunk)
            chunk = line
        else:
            chunk = candidate
    if chunk:
        existing.append(chunk)
    return existing


def build_messages(itinerary: dict, review: dict) -> list[str]:
    """Return an ordered list of MarkdownV2 message strings to send in sequence."""
    messages: list[str] = []

    # [1] Header
    _split_if_needed(render_header(itinerary, review), messages)

    # [2-N] Days
    days = itinerary.get("days", [])
    if len(days) > 10:
        # Render days 1-10 individually, summarise 11+
        for day in days[:10]:
            _split_if_needed(render_day(day), messages)
        summary_lines = [f"📋 *Days 11\\-{escape_mdv2(str(len(days)))} Summary*"]
        for day in days[10:]:
            theme = escape_mdv2(day.get("theme", ""))
            d = escape_mdv2(str(day.get("day", "?")))
            block_count = escape_mdv2(str(len(day.get("blocks", []))))
            summary_lines.append(f"Day {d}: {theme} \\({block_count} activities\\)")
        messages.append("\n".join(summary_lines))
    else:
        for day in days:
            _split_if_needed(render_day(day), messages)

    # Stay & transport
    st = render_stay_transport(itinerary)
    if st:
        _split_if_needed(st, messages)

    # Caveats
    _split_if_needed(render_caveats(itinerary), messages)

    # Enforce MAX_MESSAGES hard cap
    if len(messages) > MAX_MESSAGES:
        messages = messages[:MAX_MESSAGES - 1]
        messages.append(
            "📄 Your itinerary is too long to fit here in full — see the attached PDF for the complete plan\\."
        )

    return messages


def split_itinerary_to_messages(itinerary: dict) -> list[str]:
    """Public alias for build_messages — review dict is optional (defaults to empty)."""
    review = itinerary.get("review_verdict") or {}
    return build_messages(itinerary, review)
