"""
Locale detection + multilingual output support — Epic R17.

Locale is detected from:
  1. Explicit `locale` field in the plan request body
  2. Accept-Language HTTP header (first-match)
  3. Default: 'en'

Output language prompt is injected into the synthesis system prompt to instruct
the LLM to produce itinerary text in the user's language.

Full translation (post-hoc) is also available via translate_itinerary() for plans
already generated in English. Translations are cached in itinerary_translations.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

SUPPORTED_LOCALES = {"en", "ja", "fr", "de", "es", "zh", "ko", "pt", "it", "nl"}
DEFAULT_LOCALE = "en"

PROMPTS_DIR = Path(__file__).parent / "prompts"


def detect_locale(
    explicit_locale: Optional[str] = None,
    accept_language_header: Optional[str] = None,
) -> str:
    """Return the best-matching supported locale, falling back to 'en'."""
    if explicit_locale:
        lang = explicit_locale.split("-")[0].lower()
        if lang in SUPPORTED_LOCALES:
            return lang

    if accept_language_header:
        for part in accept_language_header.split(","):
            lang_tag = part.strip().split(";")[0].strip()
            lang = lang_tag.split("-")[0].lower()
            if lang in SUPPORTED_LOCALES:
                return lang

    return DEFAULT_LOCALE


def get_output_language_prompt(locale: str) -> str:
    """Return the locale-specific output language instruction to inject into agent prompts."""
    prompt_file = PROMPTS_DIR / locale / "synthesis_output_language.txt"
    if prompt_file.exists():
        return prompt_file.read_text(encoding="utf-8").strip()

    # Fallback: generic instruction
    locale_names = {
        "zh": "Simplified Chinese",
        "ko": "Korean",
        "pt": "Portuguese",
        "it": "Italian",
        "nl": "Dutch",
    }
    lang_name = locale_names.get(locale, locale.upper())
    return f"Write all itinerary content in {lang_name}. Use clear, concise travel-oriented language."


async def translate_itinerary(itinerary: dict, target_locale: str, llm_call_fn) -> dict:
    """
    Translate a completed English itinerary into target_locale using the LLM.
    Only translates text fields — numbers, dates, currency codes are preserved.
    Returns a new dict (original is not mutated).
    """
    if target_locale == "en":
        return itinerary

    import copy
    result = copy.deepcopy(itinerary)

    lang_name = {
        "ja": "Japanese", "fr": "French", "de": "German",
        "es": "Spanish", "zh": "Simplified Chinese", "ko": "Korean",
        "pt": "Portuguese", "it": "Italian", "nl": "Dutch",
    }.get(target_locale, target_locale.upper())

    # Translate day-by-day content in batches to keep token counts manageable
    for day in result.get("days", []):
        if day.get("theme"):
            day["theme"] = await _translate_text(day["theme"], lang_name, llm_call_fn)
        for block in day.get("blocks", []):
            for field in ("title", "description", "rationale", "crowd_note"):
                if block.get(field):
                    block[field] = await _translate_text(block[field], lang_name, llm_call_fn)

    # Translate trip summary strings
    ts = result.get("trip_summary", {})
    if ts.get("preference_match_summary"):
        ts["preference_match_summary"] = await _translate_text(
            ts["preference_match_summary"], lang_name, llm_call_fn
        )

    # Translate caveats
    if result.get("caveats"):
        translated_caveats = []
        for c in result["caveats"]:
            translated_caveats.append(await _translate_text(c, lang_name, llm_call_fn))
        result["caveats"] = translated_caveats

    return result


async def _translate_text(text: str, lang_name: str, llm_call_fn) -> str:
    if not text or len(text) < 3:
        return text
    try:
        prompt = f"Translate the following travel text to {lang_name}. Return ONLY the translation, no explanation:\n\n{text}"
        result = await llm_call_fn(
            system="You are a professional travel content translator. Preserve proper nouns, place names, and numbers.",
            user=prompt,
            model_tier="fast",
            temperature=0.1,
            max_tokens=len(text) * 3 + 100,
        )
        return result.strip()
    except Exception as exc:
        logger.warning("Translation failed for text snippet: %s", exc)
        return text  # Fallback to original on error


async def cache_translation(itinerary_id: str, locale: str, translated_state: dict) -> None:
    """Persist a translated itinerary to the DB cache."""
    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO itinerary_translations (itinerary_id, locale, translated_state)
                VALUES ($1, $2, $3::jsonb)
                ON CONFLICT (itinerary_id, locale) DO UPDATE
                SET translated_state=$3::jsonb, translated_at=now()
                """,
                __import__("uuid").UUID(itinerary_id),
                locale,
                json.dumps(translated_state),
            )
    except Exception as exc:
        logger.warning("Failed to cache translation: %s", exc)


async def get_cached_translation(itinerary_id: str, locale: str) -> Optional[dict]:
    """Fetch a cached translation if available."""
    try:
        from app.db import get_db_pool
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT translated_state FROM itinerary_translations WHERE itinerary_id=$1 AND locale=$2",
                __import__("uuid").UUID(itinerary_id),
                locale,
            )
        return dict(row["translated_state"]) if row else None
    except Exception:
        return None
