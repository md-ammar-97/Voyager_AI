import os
import time
import pytest
import httpx
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

BASE = "http://localhost:8001/api/v1"
HEALTH = "http://localhost:8001/health"


def _server_available() -> bool:
    try:
        response = httpx.get(HEALTH, timeout=2)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


@pytest.fixture(scope="session")
def client():
    if not _server_available():
        pytest.skip("Live backend is not reachable at http://localhost:8001; start it to run smoke tests")
    with httpx.Client(base_url=BASE, timeout=60) as c:
        yield c


@pytest.fixture(scope="session")
def completed_plan(client):
    """
    Returns a request_id for a completed plan.
    Preference order:
      1. Most recent completed plan from the itineraries DB table (avoids LLM cost).
      2. Create a fresh plan and poll until complete (uses Groq — may hit rate limits).
    """
    # Try to reuse an existing completed plan from DB
    db_url = os.environ.get("DATABASE_URL", "")
    if db_url:
        import asyncio

        import asyncpg

        async def _fetch():
            conn = await asyncpg.connect(db_url)
            row = await conn.fetchrow(
                "SELECT request_id::text FROM itineraries ORDER BY created_at DESC LIMIT 1"
            )
            await conn.close()
            return row

        try:
            row = asyncio.run(_fetch())
            if row:
                rid = row["request_id"]
                # Verify the plan is still retrievable via API
                check = client.get(f"/plans/{rid}")
                if check.status_code == 200 and check.json().get("status") == "complete":
                    print(f"\n[conftest] Reusing existing completed plan: {rid}")
                    return rid
        except Exception as e:
            print(f"\n[conftest] DB lookup failed ({e}), falling back to plan creation")

    # Fall back to creating a fresh plan
    r = client.post("/plans", json={"user_brief": "3 days Tokyo, budget $1500, love temples"})
    if r.status_code != 200:
        pytest.skip(
            f"POST /plans returned {r.status_code}: {r.text[:200]} — "
            "Possible Groq rate limit; retry after the daily TPD resets."
        )
    rid = r.json()["request_id"]
    print(f"\n[conftest] Created new plan: {rid} — polling up to 3 min…")
    for _ in range(36):
        time.sleep(5)
        state = client.get(f"/plans/{rid}")
        if state.status_code == 200 and state.json().get("status") == "complete":
            return rid
    pytest.skip(f"Plan {rid} did not complete within 3 minutes — skipping dependent tests")
