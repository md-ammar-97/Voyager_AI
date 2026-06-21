"""
MCP tool definitions for Voyager AI.
All 5 tools delegate to the FastAPI backend via HTTP.
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

VOYAGER_API_BASE = os.getenv("VOYAGER_API_BASE_URL", "http://localhost:8000")
_TIMEOUT = httpx.Timeout(120.0, connect=5.0)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=VOYAGER_API_BASE, timeout=_TIMEOUT)


# ── Tool schemas ──────────────────────────────────────────────────────────────

TOOL_DEFINITIONS: list[dict] = [
    {
        "name": "plan_trip",
        "description": (
            "Create a new AI-generated travel itinerary from a natural-language brief. "
            "Returns immediately with a request_id — poll get_plan_status until itinerary_ready is true, "
            "then call get_itinerary to retrieve the full plan."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "brief": {
                    "type": "string",
                    "description": "Natural-language trip description (e.g. '10 days in Japan, photography focus, $3000 budget').",
                },
                "budget_usd": {
                    "type": "number",
                    "description": "Total budget in USD. Optional — the model will infer from the brief if absent.",
                },
                "duration_days": {
                    "type": "integer",
                    "description": "Trip duration in days. Optional — inferred from brief if absent.",
                },
                "cities": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Specific cities to include. Optional — model will choose if absent.",
                },
            },
            "required": ["brief"],
        },
    },
    {
        "name": "get_plan_status",
        "description": (
            "Check the generation status of a trip plan. Poll this every 3–5 seconds after "
            "calling plan_trip until itinerary_ready is true."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "request_id": {
                    "type": "string",
                    "description": "The request_id returned by plan_trip.",
                },
            },
            "required": ["request_id"],
        },
    },
    {
        "name": "get_itinerary",
        "description": (
            "Retrieve the completed itinerary for a plan. Only call after get_plan_status "
            "returns itinerary_ready=true. Returns the full structured itinerary plus a "
            "plain-text version suitable for LLM consumption."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "request_id": {
                    "type": "string",
                    "description": "The request_id of the completed plan.",
                },
                "version": {
                    "type": "integer",
                    "description": "Itinerary version (1 = original, 2+ = refined). Defaults to latest.",
                },
            },
            "required": ["request_id"],
        },
    },
    {
        "name": "refine_plan",
        "description": (
            "Request a targeted refinement of an existing completed plan using a natural-language nudge. "
            "Returns a new request_id for the refined version — poll get_plan_status and call get_itinerary "
            "as with a new plan."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "request_id": {
                    "type": "string",
                    "description": "The request_id of the plan to refine.",
                },
                "nudge": {
                    "type": "string",
                    "description": (
                        "What to change (e.g. 'replace the Kyoto day trip with Nara, reduce food budget by 20%')."
                    ),
                },
            },
            "required": ["request_id", "nudge"],
        },
    },
    {
        "name": "request_delivery",
        "description": (
            "Queue delivery of the completed itinerary as a formatted PDF via email and/or Telegram. "
            "The plan must be complete (itinerary_ready=true) before calling this."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "request_id": {
                    "type": "string",
                    "description": "The request_id of the completed plan.",
                },
                "email": {
                    "type": "string",
                    "description": "Email address to send the itinerary PDF to.",
                },
                "telegram_chat_id": {
                    "type": "string",
                    "description": "Telegram chat ID to deliver the itinerary to.",
                },
            },
            "required": ["request_id"],
            "anyOf": [
                {"required": ["email"]},
                {"required": ["telegram_chat_id"]},
            ],
        },
    },
]


# ── Tool implementations ──────────────────────────────────────────────────────

async def _api_post(path: str, body: dict) -> dict:
    try:
        async with _client() as client:
            r = await client.post(path, json=body)
            r.raise_for_status()
            return r.json()
    except httpx.ConnectError:
        return {"error": "Cannot reach Voyager AI backend. Please start the server (uvicorn app.main:app)."}
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", str(exc))
        except Exception:
            detail = str(exc)
        return {"error": detail, "status_code": exc.response.status_code}


async def _api_get(path: str) -> dict:
    try:
        async with _client() as client:
            r = await client.get(path)
            r.raise_for_status()
            return r.json()
    except httpx.ConnectError:
        return {"error": "Cannot reach Voyager AI backend. Please start the server (uvicorn app.main:app)."}
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", str(exc))
        except Exception:
            detail = str(exc)
        return {"error": detail, "status_code": exc.response.status_code}


def _itinerary_to_text(itinerary: dict) -> str:
    """Convert structured itinerary to plain text for LLM consumption."""
    parts: list[str] = []
    ts = itinerary.get("trip_summary", {})
    parts.append(f"DESTINATION: {ts.get('destination', '?')}")
    parts.append(f"DURATION: {ts.get('duration_days', '?')} days")
    parts.append(f"CITIES: {', '.join(ts.get('cities', []))}")
    parts.append(f"EST. TOTAL: ${ts.get('estimated_total', 0):.0f}")
    parts.append("")

    for day in itinerary.get("days", []):
        parts.append(f"--- DAY {day.get('day', '?')}: {day.get('theme', '')} ---")
        for block in day.get("blocks", []):
            slot = block.get("slot", "").upper()
            title = block.get("title", "")
            desc = block.get("description", "")
            cost = block.get("estimated_cost")
            line = f"  [{slot}] {title} — {desc}"
            if cost:
                line += f" (~${cost:.0f})"
            parts.append(line)
        parts.append("")

    caveats = itinerary.get("caveats", [])
    if caveats:
        parts.append("CAVEATS:")
        for c in caveats:
            parts.append(f"  • {c}")

    return "\n".join(parts)


async def handle_plan_trip(args: dict) -> str:
    body = {"user_brief": args["brief"]}
    result = await _api_post("/api/v1/plans", body)
    if "error" in result:
        return json.dumps(result)
    return json.dumps({
        "request_id": result.get("request_id"),
        "status": result.get("status"),
        "constraints": result.get("constraints"),
        "feasibility": result.get("feasibility"),
        "counter_proposals": result.get("counter_proposals", []),
        "poll_hint": "Call get_plan_status every 3-5 seconds until itinerary_ready=true",
        "estimated_completion_seconds": 45,
    })


async def handle_get_plan_status(args: dict) -> str:
    request_id = args["request_id"]
    result = await _api_get(f"/api/v1/plans/{request_id}")
    if "error" in result:
        return json.dumps(result)

    status = result.get("status", "unknown")
    agents = result.get("agent_progress", {})
    itinerary_ready = status == "complete" and bool(result.get("final_itinerary"))

    return json.dumps({
        "status": status,
        "itinerary_ready": itinerary_ready,
        "agents": agents,
        "elapsed_seconds": None,
        "poll_hint": (
            "Call get_itinerary to retrieve the plan." if itinerary_ready
            else "Poll again in 3-5 seconds."
        ),
    })


async def handle_get_itinerary(args: dict) -> str:
    request_id = args["request_id"]
    result = await _api_get(f"/api/v1/plans/{request_id}")
    if "error" in result:
        return json.dumps(result)

    status = result.get("status", "unknown")
    if status != "complete":
        return json.dumps({
            "itinerary": None,
            "status": status,
            "message": f"Plan is not yet complete (status={status}). Poll get_plan_status until itinerary_ready=true.",
        })

    itinerary = result.get("final_itinerary")
    review = result.get("review_verdict", {})
    budget = result.get("budget_breakdown", {})

    return json.dumps({
        "itinerary": itinerary,
        "budget_breakdown": budget,
        "review_verdict": review,
        "itinerary_text": _itinerary_to_text(itinerary) if itinerary else None,
    })


async def handle_refine_plan(args: dict) -> str:
    request_id = args["request_id"]
    body = {"nudge": args["nudge"]}
    result = await _api_post(f"/api/v1/plans/{request_id}/refine", body)
    if "error" in result:
        return json.dumps(result)
    return json.dumps({
        "new_request_id": result.get("new_request_id"),
        "original_request_id": request_id,
        "nudge_interpreted_as": args["nudge"],
        "status": "pending",
        "poll_hint": "Call get_plan_status with new_request_id until itinerary_ready=true",
    })


async def handle_request_delivery(args: dict) -> str:
    request_id = args["request_id"]
    body = {
        "email": args.get("email"),
        "telegram_chat_id": args.get("telegram_chat_id"),
    }
    result = await _api_post(f"/api/v1/plans/{request_id}/delivery", body)
    if "error" in result:
        return json.dumps(result)
    return json.dumps({
        "delivery_id": result.get("delivery_id"),
        "queued_for": result.get("queued_for", []),
        "status": "queued",
        "estimated_delivery_seconds": 30,
    })


# ── Private helpers (used directly by eval tests) ────────────────────────────

def _format_itinerary_response(state: dict) -> dict:
    """Format a plan state dict for get_itinerary MCP response."""
    itinerary = state.get("final_itinerary")
    status = state.get("status", "unknown")
    ready = status == "complete" and itinerary is not None
    if not ready:
        return {
            "itinerary": None,
            "itinerary_ready": False,
            "status": status,
            "poll_hint": "Plan is not yet complete. Poll get_plan_status until itinerary_ready=true.",
        }
    review = state.get("review_verdict", {})
    budget = state.get("budget_breakdown", {})
    return {
        "itinerary": itinerary,
        "itinerary_ready": True,
        "budget_breakdown": budget,
        "review_verdict": review,
        "itinerary_text": _itinerary_to_text(itinerary),
    }


def _format_plan_response(api_response: dict) -> dict:
    """Format a raw plan API response for the plan_trip MCP tool."""
    return {
        "request_id": api_response.get("request_id"),
        "status": api_response.get("status"),
        "feasibility": api_response.get("feasibility"),
        "counter_proposals": api_response.get("counter_proposals", []),
        "constraints": api_response.get("constraints"),
        "poll_hint": "Call get_plan_status every 3-5 seconds until itinerary_ready=true",
        "estimated_completion_seconds": 45,
    }


def _handle_backend_error(exc: Exception, tool_name: str) -> str:
    """Convert an httpx exception into a human-readable string for LLM consumption."""
    import httpx
    if isinstance(exc, httpx.ConnectError):
        return (
            f"Cannot reach the Voyager AI server to call '{tool_name}'. "
            "Please start the backend: uvicorn app.main:app --reload --port 8000"
        )
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        try:
            detail = exc.response.json().get("detail", str(exc))
        except Exception:
            detail = str(exc)
        return f"Backend returned HTTP {code} for '{tool_name}': {detail}"
    return f"Unexpected error calling '{tool_name}': {exc}"


HANDLERS: dict[str, Any] = {
    "plan_trip": handle_plan_trip,
    "get_plan_status": handle_get_plan_status,
    "get_itinerary": handle_get_itinerary,
    "refine_plan": handle_refine_plan,
    "request_delivery": handle_request_delivery,
}
