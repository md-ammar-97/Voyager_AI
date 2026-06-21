"""
PDF renderer — fpdf2 (pure Python, cross-platform, no native deps).
"""

import asyncio
import logging
from typing import Any

try:
    from weasyprint import HTML
except Exception:  # pragma: no cover - optional renderer dependency
    HTML = None

logger = logging.getLogger(__name__)

_MARGIN = 15
_PAGE_W = 210  # A4 mm
_CONTENT_W = _PAGE_W - 2 * _MARGIN


def _safe(text: Any, max_len: int = 200) -> str:
    """Truncate and strip characters outside the latin-1 range (fpdf2 Helvetica limitation)."""
    s = str(text or "")[:max_len]
    # Replace common Unicode punctuation with latin-1 equivalents
    _REPLACEMENTS = {
        "•": "-",  # bullet •
        "’": "'",  # right single quotation
        "‘": "'",  # left single quotation
        "“": '"',  # left double quotation
        "”": '"',  # right double quotation
        "–": "-",  # en dash
        "—": "--", # em dash
        "…": "...",# ellipsis
        "·": "-",  # middle dot
    }
    for char, replacement in _REPLACEMENTS.items():
        s = s.replace(char, replacement)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def _build_pdf(itinerary_dict: dict, review_pass: bool, score: float) -> bytes:
    from fpdf import FPDF  # type: ignore[import-untyped]

    trip = itinerary_dict.get("trip_summary", {})
    destination = _safe(trip.get("destination", "Your Trip"))
    duration = int(trip.get("duration_days") or 0)
    cities = ", ".join(trip.get("cities") or [])
    total = float(trip.get("estimated_total") or 0)
    currency = _safe(trip.get("budget_currency", "USD"))
    caveats = trip.get("caveats") or []
    days = itinerary_dict.get("days") or []

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=_MARGIN)
    pdf.set_margins(_MARGIN, _MARGIN, _MARGIN)

    # ── Cover page ────────────────────────────────────────────────────────────
    pdf.add_page()

    pdf.set_fill_color(0, 0, 0)
    pdf.rect(0, 0, _PAGE_W, 60, "F")

    pdf.set_y(15)
    pdf.set_font("Helvetica", "B", 22)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 10, "Voyager AI", ln=1, align="C")
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(180, 180, 180)
    pdf.cell(0, 8, "AI-Powered Travel Itinerary", ln=1, align="C")

    pdf.set_y(75)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "B", 28)
    pdf.cell(0, 14, destination, ln=1, align="C")

    pdf.set_font("Helvetica", "", 13)
    pdf.set_text_color(80, 80, 80)
    if duration:
        pdf.cell(0, 8, f"{duration} days", ln=1, align="C")
    if cities:
        pdf.cell(0, 8, cities, ln=1, align="C")
    if total:
        pdf.cell(0, 8, f"Estimated total: {currency} {total:,.0f}", ln=1, align="C")

    if review_pass:
        pdf.ln(6)
        pdf.set_text_color(74, 103, 65)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, f"PLAN VERIFIED  ({round(score)}/100)", ln=1, align="C")

    if caveats:
        pdf.ln(10)
        pdf.set_font("Helvetica", "I", 10)
        pdf.set_text_color(120, 120, 120)
        for caveat in caveats[:4]:
            pdf.multi_cell(_CONTENT_W, 6, f"- {_safe(caveat, 160)}")

    # ── Day pages ────────────────────────────────────────────────────────────
    for day_data in days:
        pdf.add_page()
        day_num = int(day_data.get("day") or 0)
        city = _safe(day_data.get("city", ""))
        theme = _safe(day_data.get("theme", ""))
        date = _safe(day_data.get("date", ""))
        logistics_note = _safe(day_data.get("day_logistics_note", ""), 300)
        day_cost = float(day_data.get("estimated_day_cost") or 0)
        blocks = day_data.get("blocks") or []

        # Day header bar
        pdf.set_fill_color(240, 240, 240)
        pdf.rect(_MARGIN, pdf.get_y(), _CONTENT_W, 22, "F")
        pdf.set_y(pdf.get_y() + 3)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(0, 0, 0)
        day_label = f"Day {day_num}" + (f" - {city}" if city else "") + (f"  |  {date}" if date else "")
        pdf.cell(0, 8, _safe(day_label, 200), ln=1)
        pdf.set_font("Helvetica", "", 11)
        pdf.set_text_color(60, 60, 60)
        if theme:
            pdf.cell(0, 6, theme, ln=1)
        pdf.ln(4)

        # Blocks
        slot_label_map = {"morning": "Morning", "afternoon": "Afternoon", "evening": "Evening"}
        current_slot = None
        for block in blocks:
            slot = block.get("slot", "")
            if slot != current_slot:
                current_slot = slot
                pdf.set_font("Helvetica", "B", 10)
                pdf.set_text_color(100, 100, 100)
                pdf.cell(0, 5, slot_label_map.get(slot, slot.upper()), ln=1)

            title = _safe(block.get("title", ""))
            desc = _safe(block.get("description", ""), 300)
            cost = block.get("est_cost")
            duration_min = block.get("duration_min")

            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(0, 0, 0)
            cost_str = f"  ~{block.get('est_cost_currency','USD')} {cost:.0f}" if cost else ""
            dur_str = f"  {duration_min}min" if duration_min else ""
            pdf.cell(0, 6, _safe(f"{title}{cost_str}{dur_str}", 200), ln=1)

            if desc:
                pdf.set_font("Helvetica", "", 10)
                pdf.set_text_color(60, 60, 60)
                pdf.multi_cell(_CONTENT_W, 5, desc)

            pdf.ln(2)

        # Logistics note + day cost
        if logistics_note:
            pdf.ln(2)
            pdf.set_font("Helvetica", "I", 10)
            pdf.set_text_color(100, 100, 100)
            pdf.multi_cell(_CONTENT_W, 5, f"Note: {logistics_note}")

        if day_cost:
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(0, 0, 0)
            pdf.cell(0, 5, f"Estimated day cost: {currency} {day_cost:,.0f}", ln=1)

    # ── Footer on each page ──────────────────────────────────────────────────
    # fpdf2 auto_page_break handles this; just return bytes
    return bytes(pdf.output())


def _text_only_pdf(text: str = "Voyager AI itinerary") -> bytes:
    return _build_pdf(
        {
            "trip_summary": {
                "destination": "Your Trip",
                "duration_days": 0,
                "cities": [],
                "caveats": [_safe(text, 160)] if text else [],
            },
            "days": [],
        },
        review_pass=False,
        score=0.0,
    )


def _render_html_to_pdf(html: str) -> bytes:
    try:
        if HTML is None:
            raise RuntimeError("WeasyPrint HTML renderer is unavailable")
        return bytes(HTML(string=html).write_pdf())
    except MemoryError:
        logger.warning("HTML PDF render exhausted memory; using text-only fallback")
        return _text_only_pdf(html)
    except Exception as exc:
        logger.warning("HTML PDF render failed (%s); using text-only fallback", exc)
        return _text_only_pdf(html)


async def render_pdf(itinerary_dict: dict, review_pass: bool = False, score: float = 0.0) -> bytes:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _build_pdf, itinerary_dict, review_pass, score)
