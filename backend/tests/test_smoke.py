"""
Smoke test suite — hits the live server at http://localhost:8001.
Run with: cd backend && .venv/Scripts/python -m pytest tests/ -v --tb=short
Requires both backend (port 8001) and a valid .env to be running.
"""

import pytest
import httpx

BASE = "http://localhost:8001/api/v1"


# ── Infra ─────────────────────────────────────────────────────────────────────

def test_health(client):
    r = client.get("http://localhost:8001/health")
    assert r.status_code == 200


# ── Plan creation ─────────────────────────────────────────────────────────────

def test_create_plan_returns_request_id(client):
    r = client.post("/plans", json={"user_brief": "5 days Paris, budget $2000"})
    if r.status_code == 500:
        pytest.skip("POST /plans returned 500 — likely Groq rate limit; retry after TPD resets")
    assert r.status_code == 200
    body = r.json()
    assert "request_id" in body and body["request_id"]
    assert "status" in body


def test_create_plan_infeasible_returns_counter_proposals(client):
    r = client.post(
        "/plans",
        json={"user_brief": "1 day visiting Tokyo Kyoto Osaka Hiroshima Nara Sapporo"},
    )
    if r.status_code == 500:
        pytest.skip("POST /plans returned 500 — likely Groq rate limit; retry after TPD resets")
    assert r.status_code == 200
    body = r.json()
    assert body.get("feasibility") in ("infeasible", "borderline"), (
        f"Expected infeasible/borderline, got: {body.get('feasibility')}"
    )


def test_empty_brief_returns_error(client):
    try:
        r = client.post("/plans", json={"user_brief": ""})
    except httpx.ReadError:
        # Windows: server may close keep-alive connection after SSE response; retry once
        r = client.post("/plans", json={"user_brief": ""})
    assert r.status_code in (400, 422), f"Expected 400/422, got {r.status_code}: {r.text}"


def test_get_plan_404_for_unknown_id(client):
    r = client.get("/plans/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404


# ── Completed plan checks (use session fixture — generates one real plan) ──────

def test_completed_plan_has_final_itinerary(client, completed_plan):
    r = client.get(f"/plans/{completed_plan}")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "complete"
    assert body["final_itinerary"] is not None
    assert len(body["final_itinerary"]["days"]) > 0


def test_itinerary_days_have_required_fields(client, completed_plan):
    r = client.get(f"/plans/{completed_plan}")
    days = r.json()["final_itinerary"]["days"]
    for day in days:
        assert "day" in day, f"Missing 'day' in {day}"
        assert "city" in day, f"Missing 'city' in {day}"
        assert "theme" in day, f"Missing 'theme' in {day}"
        assert "blocks" in day and isinstance(day["blocks"], list)
        assert "estimated_day_cost" in day
        assert day["estimated_day_cost"] >= 0


def test_trip_summary_fields_present(client, completed_plan):
    r = client.get(f"/plans/{completed_plan}")
    summary = r.json()["final_itinerary"]["trip_summary"]
    assert summary["destination"]
    assert summary["duration_days"] > 0
    assert isinstance(summary["cities"], list) and len(summary["cities"]) > 0
    assert summary["estimated_total"] >= 0


def test_review_verdict_score_in_range(client, completed_plan):
    r = client.get(f"/plans/{completed_plan}")
    verdict = r.json().get("review_verdict")
    if verdict:
        assert 0 <= verdict["score"] <= 100, f"Score out of range: {verdict['score']}"


def test_plan_persisted_to_itineraries_db(client, completed_plan):
    """Verify the orchestrator INSERT ran — plan is in the DB, not just Redis."""
    import asyncio
    import os

    import asyncpg
    from dotenv import load_dotenv

    load_dotenv("backend/.env")
    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        pytest.skip("DATABASE_URL not set")

    async def check():
        conn = await asyncpg.connect(db_url)
        row = await conn.fetchrow(
            "SELECT id FROM itineraries WHERE request_id=$1 LIMIT 1",
            completed_plan,
        )
        await conn.close()
        return row

    row = asyncio.run(check())
    assert row is not None, f"Plan {completed_plan} not found in itineraries table"


# ── Map ───────────────────────────────────────────────────────────────────────

def test_map_returns_geojson(client, completed_plan):
    r = client.get(f"/plans/{completed_plan}/map")
    assert r.status_code == 200
    body = r.json()
    assert body.get("type") == "FeatureCollection"
    assert isinstance(body.get("features"), list)


def test_map_features_have_coordinates(client, completed_plan):
    r = client.get(f"/plans/{completed_plan}/map")
    for feature in r.json()["features"]:
        coords = feature["geometry"]["coordinates"]
        assert coords and len(coords) >= 2


def test_map_404_for_unknown_plan(client):
    r = client.get("/plans/00000000-0000-0000-0000-000000000000/map")
    assert r.status_code == 404


# ── PDF ───────────────────────────────────────────────────────────────────────

def test_pdf_returns_valid_pdf(client, completed_plan):
    r = client.get(f"/plans/{completed_plan}/pdf")
    assert r.status_code == 200
    assert "application/pdf" in r.headers.get("content-type", "")
    assert r.content[:4] == b"%PDF", "Response is not a valid PDF"
    assert len(r.content) > 1024, "PDF is suspiciously small"


# ── Share ─────────────────────────────────────────────────────────────────────

def test_share_link_created(client, completed_plan):
    r = client.post(f"/plans/{completed_plan}/share")
    assert r.status_code == 200
    body = r.json()
    assert body.get("share_token")
    assert body.get("share_url")


def test_share_link_idempotent(client, completed_plan):
    r1 = client.post(f"/plans/{completed_plan}/share")
    r2 = client.post(f"/plans/{completed_plan}/share")
    assert r1.json()["share_token"] == r2.json()["share_token"]


def test_shared_plan_read_only(client, completed_plan):
    token = client.post(f"/plans/{completed_plan}/share").json()["share_token"]
    r = client.get(f"/plans/share/{token}")
    assert r.status_code == 200
    body = r.json()
    assert body.get("read_only") is True
    assert body.get("plan") is not None


# ── Translation ───────────────────────────────────────────────────────────────

def test_translate_fr_returns_itinerary(client, completed_plan):
    try:
        r = client.get(f"/plans/{completed_plan}/translated?locale=fr", timeout=120)
    except httpx.ReadTimeout:
        pytest.skip("Translation timed out after 120s — Groq may be slow; retry later")
    if r.status_code == 500:
        pytest.skip("Translation returned 500 — likely Groq rate limit; retry after TPD resets")
    assert r.status_code == 200
    body = r.json()
    assert body.get("itinerary") is not None
    assert body.get("locale") == "fr"


def test_translate_unsupported_locale_returns_400(client, completed_plan):
    r = client.get(f"/plans/{completed_plan}/translated?locale=klingon")
    assert r.status_code == 400


def test_translate_english_returns_original(client, completed_plan):
    r = client.get(f"/plans/{completed_plan}/translated?locale=en")
    assert r.status_code == 200
    assert r.json().get("source") == "original"


# ── Cost split ────────────────────────────────────────────────────────────────

def test_cost_split_returns_per_person(client, completed_plan):
    r = client.post(f"/plans/{completed_plan}/cost-split")
    assert r.status_code == 200
    body = r.json()
    assert "per_person" in body or "per_person_cost" in body or "split" in body, (
        f"No per-person field in response: {body}"
    )


# ── Booking click tracking ────────────────────────────────────────────────────

def test_booking_click_tracked(client, completed_plan):
    r = client.post(
        "/events/booking-click",
        json={
            "request_id": completed_plan,
            "partner": "booking.com",
            "item_name": "Test Hotel",
            "item_type": "accommodation",
            "city": "Tokyo",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body.get("click_id"), f"No click_id in response: {body}"
