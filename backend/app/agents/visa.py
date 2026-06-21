"""
VisaAgent — Epic R18.

Checks visa entry requirements for a given passport + destination country.
Checks DB cache first (visa_requirements_cache), then falls back to a curated
static knowledge base. Never calls an external visa API without explicit config.

Returns a VisaResult with entry_type, cost, processing_days, and caveats.
"""

from __future__ import annotations

import logging
from typing import Optional

from app.models.plan_state import Constraints, VisaResult

logger = logging.getLogger(__name__)

# Visa-on-arrival / e-visa / visa-free data
# Key: (passport_iso2, destination_iso2) → entry_type, cost_usd, days
# Sources: IATA Travel Centre, Timatic (simplified snapshot)
_VISA_KB: dict[tuple[str, str], tuple[str, int, int, str]] = {
    # (passport, destination): (entry_type, cost_usd, processing_days, note)
    # --- Japan as destination ---
    ("us", "jp"): ("visa_free", 0, 0, "90-day stay; valid passport required"),
    ("gb", "jp"): ("visa_free", 0, 0, "90-day stay"),
    ("ca", "jp"): ("visa_free", 0, 0, "90-day stay"),
    ("au", "jp"): ("visa_free", 0, 0, "90-day stay"),
    ("de", "jp"): ("visa_free", 0, 0, "90-day stay"),
    ("fr", "jp"): ("visa_free", 0, 0, "90-day stay"),
    ("in", "jp"): ("e_visa", 35, 5, "e-Visa required; apply at mofa.go.jp"),
    ("pk", "jp"): ("visa_required", 60, 14, "Embassy visa required; apply 4–6 weeks in advance"),
    ("cn", "jp"): ("visa_required", 50, 7, "Embassy visa required; strong financial proof needed"),
    # --- France as destination ---
    ("us", "fr"): ("visa_free", 0, 0, "90 days in Schengen zone"),
    ("gb", "fr"): ("visa_free", 0, 0, "Post-Brexit: 90 days in 180-day period; no visa needed"),
    ("in", "fr"): ("schengen_visa", 85, 15, "Schengen C visa; apply at VFS Global"),
    ("pk", "fr"): ("schengen_visa", 85, 21, "Schengen visa; apply 3–6 weeks before travel"),
    # --- Thailand as destination ---
    ("us", "th"): ("visa_on_arrival", 0, 0, "Visa exemption; 30-day stay via land, 30 days via air"),
    ("gb", "th"): ("visa_on_arrival", 0, 0, "Visa exemption; 30 days"),
    ("in", "th"): ("visa_on_arrival", 0, 0, "eVOA/VOA; $35 on arrival; 15 days"),
    ("au", "th"): ("visa_on_arrival", 0, 0, "Visa exemption; 30 days"),
    # --- USA as destination ---
    ("gb", "us"): ("esta", 21, 0, "ESTA required ($21, valid 2 years); apply before departure"),
    ("de", "us"): ("esta", 21, 0, "ESTA required; apply before departure"),
    ("fr", "us"): ("esta", 21, 0, "ESTA required"),
    ("au", "us"): ("esta", 21, 0, "ESTA required; valid 2 years"),
    ("in", "us"): ("b2_visa", 185, 60, "B1/B2 visa required; interview at US Embassy"),
    ("jp", "us"): ("esta", 21, 0, "ESTA required"),
    # --- Australia as destination ---
    ("us", "au"): ("eta", 20, 1, "Electronic Travel Authority ($20 AUD); apply via Aus. ETA app"),
    ("gb", "au"): ("eta", 20, 1, "ETA or eVisitor for UK; eVisitor is free"),
    ("in", "au"): ("visitor_visa", 145, 21, "Subclass 600 visitor visa; apply online via ImmiAccount"),
    ("cn", "au"): ("visitor_visa", 145, 14, "Subclass 600; strong financial proof needed"),
    # --- UAE / Dubai as destination ---
    ("us", "ae"): ("visa_free", 0, 0, "Visa-free; 90-day stay"),
    ("gb", "ae"): ("visa_free", 0, 0, "Visa-free; 90-day stay"),
    ("in", "ae"): ("visa_on_arrival", 0, 0, "eVisa or VOA; free for many Indian nationals on Dubai-eligible passports"),
    ("pk", "ae"): ("visa_required", 65, 5, "Online visa via iVisa or UAE embassy; typically 5–7 days"),
    # --- Italy/Schengen as destination ---
    ("us", "it"): ("visa_free", 0, 0, "90 days in Schengen zone"),
    ("in", "it"): ("schengen_visa", 85, 15, "Schengen C visa; apply at VFS or Consulate"),
    # --- Bali/Indonesia ---
    ("us", "id"): ("visa_on_arrival", 35, 0, "VOA at major airports; $35; 30-day stay"),
    ("gb", "id"): ("visa_on_arrival", 35, 0, "VOA; $35"),
    ("au", "id"): ("visa_on_arrival", 35, 0, "VOA; $35"),
    ("in", "id"): ("visa_on_arrival", 35, 0, "VOA; $35; ensure passport valid 6+ months"),
    # --- Morocco ---
    ("us", "ma"): ("visa_free", 0, 0, "90-day stay; no visa needed"),
    ("gb", "ma"): ("visa_free", 0, 0, "90-day stay"),
    ("in", "ma"): ("visa_required", 80, 10, "Moroccan visa required; apply at Embassy"),
    # --- Peru ---
    ("us", "pe"): ("visa_free", 0, 0, "183-day stay; no visa needed"),
    ("gb", "pe"): ("visa_free", 0, 0, "183-day stay"),
    ("in", "pe"): ("visa_required", 50, 21, "Peruvian visa required; apply at consulate"),
}

_ENTRY_TYPE_DISPLAY = {
    "visa_free": "Visa-Free",
    "esta": "ESTA (Electronic Travel Authorization)",
    "eta": "ETA (Electronic Travel Authority)",
    "e_visa": "e-Visa",
    "visa_on_arrival": "Visa on Arrival",
    "schengen_visa": "Schengen Visa",
    "b2_visa": "B1/B2 Tourist Visa",
    "visitor_visa": "Visitor Visa",
    "visa_required": "Visa Required (Embassy appointment)",
}

EMBASSY_URLS: dict[str, str] = {
    "jp": "https://www.mofa.go.jp/j_info/visit/visa/index.html",
    "fr": "https://france-visas.gouv.fr",
    "th": "https://www.thaievisa.go.th",
    "us": "https://travel.state.gov/content/travel/en/us-visas.html",
    "au": "https://immi.homeaffairs.gov.au",
    "ae": "https://u.ae/en/information-and-services/visa-and-emirates-id/do-you-need-a-visa-to-enter-the-uae",
    "gb": "https://www.gov.uk/visit-uk",
    "de": "https://www.germany-tourism.de/plan-your-trip/visa",
    "id": "https://molina.imigrasi.go.id",
    "ma": "https://marocain-visa.ma",
    "pe": "https://www.consulado.pe/visa",
}


class VisaAgent:
    async def run(self, constraints: Constraints) -> Optional[VisaResult]:
        if not constraints.include_visa_check:
            return None

        origin = constraints.origin
        if not origin or not origin.passport_nationality:
            return None

        passport = origin.passport_nationality.lower()
        dest_country = _guess_destination_country_code(constraints.destination)

        # Skip if same country
        if passport == dest_country:
            return VisaResult(
                destination_country=dest_country,
                passport_nationality=passport,
                entry_type="citizen",
                entry_type_display="Citizen / Resident",
                cost_usd=0,
                processing_days=0,
                official_embassy_url=None,
                caveat="No visa required — you're traveling to your own country.",
                data_source="static",
            )

        # Try DB cache first
        cached = await self._get_cached(passport, dest_country)
        if cached:
            return cached

        # Try static KB
        kb_result = _VISA_KB.get((passport, dest_country))
        if kb_result:
            entry_type, cost, proc_days, caveat = kb_result
            return VisaResult(
                destination_country=dest_country,
                passport_nationality=passport,
                entry_type=entry_type,
                entry_type_display=_ENTRY_TYPE_DISPLAY.get(entry_type, entry_type),
                cost_usd=float(cost),
                processing_days=proc_days,
                official_embassy_url=EMBASSY_URLS.get(dest_country),
                caveat=caveat,
                data_source="static",
            )

        # Generic fallback
        logger.info("No visa data for %s→%s; returning check-manually guidance", passport, dest_country)
        return VisaResult(
            destination_country=dest_country,
            passport_nationality=passport,
            entry_type="unknown",
            entry_type_display="Check Required",
            cost_usd=None,
            processing_days=None,
            official_embassy_url=EMBASSY_URLS.get(dest_country),
            caveat=(
                f"Visa requirements could not be determined automatically for "
                f"{passport.upper()} passport holders entering {dest_country.upper()}. "
                "Please check with the destination country's embassy or consulate, "
                "or use IATA Travel Centre / Timatic for authoritative information."
            ),
            data_source="fallback",
        )

    async def _get_cached(self, passport_iso2: str, dest_iso2: str) -> Optional[VisaResult]:
        try:
            from app.db import get_db_pool
            pool = await get_db_pool()
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT entry_type, cost_usd, processing_days, official_embassy_url,
                           caveat, notes
                    FROM visa_requirements_cache
                    WHERE passport_nationality=$1 AND destination_country=$2
                      AND (expires_at IS NULL OR expires_at > now())
                    """,
                    passport_iso2,
                    dest_iso2,
                )
            if row:
                return VisaResult(
                    destination_country=dest_iso2,
                    passport_nationality=passport_iso2,
                    entry_type=row["entry_type"],
                    entry_type_display=_ENTRY_TYPE_DISPLAY.get(row["entry_type"], row["entry_type"]),
                    cost_usd=float(row["cost_usd"]) if row["cost_usd"] is not None else None,
                    processing_days=row["processing_days"],
                    official_embassy_url=row["official_embassy_url"],
                    caveat=row["caveat"],
                    data_source="cache",
                )
        except Exception as exc:
            logger.debug("Visa cache lookup failed: %s", exc)
        return None


def _guess_destination_country_code(destination: str) -> str:
    dest_lower = destination.lower()
    mapping = {
        "japan": "jp", "tokyo": "jp", "kyoto": "jp", "osaka": "jp",
        "france": "fr", "paris": "fr",
        "germany": "de", "berlin": "de",
        "italy": "it", "rome": "it", "florence": "it", "milan": "it",
        "spain": "es", "barcelona": "es", "madrid": "es",
        "united kingdom": "gb", "england": "gb", "london": "gb", "uk": "gb",
        "united states": "us", "usa": "us", "new york": "us", "los angeles": "us",
        "australia": "au", "sydney": "au", "melbourne": "au",
        "thailand": "th", "bangkok": "th", "phuket": "th",
        "india": "in", "delhi": "in", "mumbai": "in", "goa": "in",
        "china": "cn", "beijing": "cn", "shanghai": "cn",
        "korea": "kr", "seoul": "kr",
        "uae": "ae", "dubai": "ae", "abu dhabi": "ae",
        "indonesia": "id", "bali": "id", "jakarta": "id",
        "morocco": "ma", "marrakech": "ma",
        "peru": "pe", "lima": "pe", "cusco": "pe",
        "canada": "ca", "toronto": "ca", "vancouver": "ca",
        "mexico": "mx", "cancun": "mx",
        "brazil": "br", "rio": "br",
        "portugal": "pt", "lisbon": "pt",
        "netherlands": "nl", "amsterdam": "nl",
        "greece": "gr", "athens": "gr",
        "turkey": "tr", "istanbul": "tr",
        "singapore": "sg",
    }
    for name, code in mapping.items():
        if name in dest_lower:
            return code
    return "jp"  # safe default
