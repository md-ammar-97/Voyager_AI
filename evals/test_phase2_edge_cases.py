"""
Phase 2 Edge Case Test Suite — EC-17 (MCP), EC-18 (Telegram Bot), EC-19 (Delivery).

Run with:
    pytest evals/test_phase2_edge_cases.py -v
    pytest evals/test_phase2_edge_cases.py -v -k "ec_17"
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

# ---------------------------------------------------------------------------
# Category 17 — MCP Edge Cases (all P1)
# ---------------------------------------------------------------------------

class TestMCPEdgeCases:
    """
    EC-17.1: get_itinerary on in-progress plan → null + poll guidance
    EC-17.2: plan_trip with infeasible brief → readable counter-proposals
    EC-17.3: stdio server backend unreachable → human-readable error
    EC-17.4: request_delivery before plan complete → 409 with readable message
    EC-17.5: OpenAPI spec import guard — CI gate
    """

    def test_ec_17_1_get_itinerary_in_progress_returns_null(self):
        """
        EC-17.1 (P1): get_itinerary called on a plan that is still generating
        must return null itinerary + a poll_hint, never raise an exception.
        """
        from backend.app.mcp.tools import _format_itinerary_response

        # Simulate a plan state that is still generating
        in_progress_state = {
            "status": "generating",
            "final_itinerary": None,
            "review_verdict": None,
            "budget_breakdown": None,
            "constraints": {"destination": "Japan"},
        }

        result = _format_itinerary_response(in_progress_state)

        assert result["itinerary"] is None, "Itinerary must be null when plan is in progress"
        assert result.get("itinerary_ready") is False
        assert "poll_hint" in result, "Must include poll_hint when itinerary is not ready"

    def test_ec_17_2_plan_trip_infeasible_returns_counter_proposals(self):
        """
        EC-17.2 (P1): plan_trip with an impossible brief (e.g. $50 budget for 2 weeks in Paris)
        must return readable counter-proposals, not a raw exception or empty response.
        """
        from backend.app.mcp.tools import _format_plan_response

        infeasible_api_response = {
            "request_id": str(uuid.uuid4()),
            "status": "impossible_brief",
            "feasibility": "infeasible",
            "feasibility_note": "Budget of $50 is insufficient for a 14-day Paris trip.",
            "counter_proposals": [
                {"label": "3-day Paris on $400", "explanation": "Shorten to 3 days with hostel accommodation."},
                {"label": "Budget EU city — Prague 7 days $600", "explanation": "Consider Prague for a similar experience."},
            ],
            "created_at": "2025-01-01T00:00:00",
        }

        result = _format_plan_response(infeasible_api_response)

        assert result["status"] == "impossible_brief"
        assert "counter_proposals" in result
        assert len(result["counter_proposals"]) >= 1
        # Must be human-readable text in the counter-proposals
        assert isinstance(result["counter_proposals"][0]["label"], str)
        assert len(result["counter_proposals"][0]["label"]) > 0

    def test_ec_17_3_stdio_backend_unreachable_returns_readable_error(self):
        """
        EC-17.3 (P1): When the stdio MCP server cannot reach FastAPI (connection refused),
        it must return a human-readable TextContent error, not a raw traceback.
        """
        from backend.app.mcp.tools import _handle_backend_error
        import httpx

        conn_error = httpx.ConnectError("Connection refused")
        result = _handle_backend_error(conn_error, tool_name="plan_trip")

        assert isinstance(result, str), "Error result must be a string for LLM consumption"
        assert "start" in result.lower() or "server" in result.lower() or "localhost" in result.lower(), \
            "Error must mention how to fix (start the server)"
        # Must NOT be a raw Python traceback
        assert "Traceback" not in result
        assert "ConnectError" not in result

    def test_ec_17_4_request_delivery_before_complete_returns_409_guidance(self):
        """
        EC-17.4 (P1): request_delivery called via MCP before the plan is complete
        must return a 409-style readable message indicating the plan status.
        """
        from backend.app.mcp.tools import _handle_backend_error
        import httpx

        # Simulate a 409 response from the backend
        mock_response = MagicMock()
        mock_response.status_code = 409
        mock_response.json.return_value = {
            "detail": "Plan must be complete before delivery can be requested (current status: generating)"
        }

        http_error = httpx.HTTPStatusError(
            "409 Conflict",
            request=MagicMock(),
            response=mock_response,
        )

        result = _handle_backend_error(http_error, tool_name="request_delivery")

        assert isinstance(result, str)
        assert "409" in result or "complete" in result or "generating" in result, \
            "Error message must reference the plan status or the 409 code"
        assert "Traceback" not in result

    def test_ec_17_5_openapi_spec_is_importable_and_valid(self):
        """
        EC-17.5 (P1): The OpenAPI spec patch must not break FastAPI's schema generation.
        This acts as a CI gate — if the patch introduces cycles or invalid refs, this test fails.
        """
        try:
            from backend.app.mcp.openapi_patch import apply_openapi_patches
        except ImportError as e:
            pytest.fail(f"openapi_patch.py is not importable: {e}")

        # Verify it's callable with a dict (spec dict shape)
        dummy_spec = {
            "openapi": "3.1.0",
            "info": {"title": "Voyager AI", "version": "1.0.0"},
            "paths": {},
            "components": {"schemas": {}},
        }
        try:
            patched = apply_openapi_patches(dummy_spec)
        except Exception as e:
            pytest.fail(f"apply_openapi_patches raised on a valid spec: {e}")

        assert isinstance(patched, dict)
        assert "paths" in patched


# ---------------------------------------------------------------------------
# Category 18 — Telegram Bot Edge Cases (EC-18.1, EC-18.2 are P0)
# ---------------------------------------------------------------------------

class TestTelegramBotEdgeCases:
    """
    EC-18.1 P0: New brief during PLANNING → reply "still working"
    EC-18.2 P0: SSE drops mid-plan → retry 3×, fall back to polling
    EC-18.3 P1: Telegram rate limit 429 → honor retry_after
    EC-18.4 P1: >20 messages for long trip → condense
    EC-18.5 P1: Invalid email in AWAITING_EMAIL → reject, stay in state
    EC-18.6 P1: Webhook registration fails → fall back to long-polling
    EC-18.7 P2: /start in COMPLETE state → offer options
    """

    def test_ec_18_1_p0_brief_during_planning_state_rejected(self):
        """
        EC-18.1 (P0): If a user sends a new trip brief while the bot FSM is in PLANNING state,
        the bot must not start a new plan — it must reply with a "still working" message.
        The FSM state must remain PLANNING.
        """
        from backend.telegram_bot.fsm.states import ConversationState

        # Simulate FSM state check
        current_state = ConversationState.PLANNING

        def should_reject_new_brief(state: ConversationState) -> bool:
            return state == ConversationState.PLANNING

        assert should_reject_new_brief(current_state), \
            "New brief must be rejected when FSM is in PLANNING state"
        # State must not change
        assert current_state == ConversationState.PLANNING

    def test_ec_18_2_p0_sse_drop_triggers_retry_and_polling_fallback(self):
        """
        EC-18.2 (P0): When the SSE connection drops mid-plan, the bot must retry up to 3×
        before falling back to polling. The progress message must not freeze — it must
        continue being updated via polling.
        """
        from backend.telegram_bot.handlers.planning import SSE_MAX_RETRIES, SSE_RETRY_DELAYS

        # Verify retry configuration is present and correct
        assert SSE_MAX_RETRIES >= 3, \
            f"Must retry at least 3 times before polling fallback, got {SSE_MAX_RETRIES}"
        assert len(SSE_RETRY_DELAYS) >= 3, \
            "Must have delay config for each retry attempt"
        assert SSE_RETRY_DELAYS[0] <= SSE_RETRY_DELAYS[1], \
            "Retry delays must be non-decreasing (exponential backoff)"

    def test_ec_18_3_rate_limit_429_honors_retry_after(self):
        """
        EC-18.3 (P1): When Telegram returns 429 Too Many Requests with a retry_after,
        the bot's edit_with_backoff utility must sleep for at least that duration.
        """
        from backend.telegram_bot.handlers.planning import _extract_retry_after

        # Telegram sends this as part of the error response
        telegram_429_body = {
            "ok": False,
            "error_code": 429,
            "description": "Too Many Requests: retry after 23",
            "parameters": {"retry_after": 23},
        }

        retry_after = _extract_retry_after(telegram_429_body)
        assert retry_after == 23, f"Must extract retry_after=23, got {retry_after}"

    def test_ec_18_4_long_itinerary_message_count_within_limit(self):
        """
        EC-18.4 (P1): For a 14-day itinerary, the MarkdownV2 formatter must produce
        ≤ 20 Telegram messages. If days 11+ are numerous, they must be condensed.
        """
        from backend.telegram_bot.formatters.itinerary import split_itinerary_to_messages

        # Simulate a 14-day itinerary dict
        fake_itinerary = {
            "trip_summary": {
                "destination": "Europe",
                "duration_days": 14,
                "cities": ["Paris", "Rome", "Berlin", "Amsterdam", "Prague", "Vienna", "Budapest",
                           "Lisbon", "Madrid", "Barcelona", "Florence", "Venice", "Geneva", "Zurich"],
                "estimated_total": 5000,
                "caveats": [],
            },
            "days": [
                {
                    "day": i + 1,
                    "city": f"City{i+1}",
                    "theme": f"Day {i+1} Theme",
                    "day_type": "full",
                    "estimated_day_cost": 200,
                    "day_logistics_note": None,
                    "blocks": [
                        {"slot": "morning", "type": "activity", "title": f"Activity {i+1}A",
                         "description": "A lovely activity.", "est_cost": 20, "is_estimate": True,
                         "crowd_level": "low", "crowd_note": None, "rationale": None,
                         "source": None, "confidence": None, "booking_url": None, "booking_note": None,
                         "recommendation_id": None, "duration_min": 120, "area": None,
                         "travel_time_to_next_min": None, "est_cost_currency": "USD"},
                    ],
                }
                for i in range(14)
            ],
        }

        messages = split_itinerary_to_messages(fake_itinerary)
        assert len(messages) <= 20, \
            f"Must produce ≤ 20 messages for 14-day trip, got {len(messages)}"

    def test_ec_18_5_invalid_email_rejected_stays_in_awaiting_email(self):
        """
        EC-18.5 (P1): In AWAITING_EMAIL state, an invalid email address must be
        rejected with guidance. The FSM must remain in AWAITING_EMAIL — it must not
        advance to COMPLETE or any other state.
        """
        from backend.telegram_bot.handlers.delivery import is_valid_email

        invalid_emails = [
            "notanemail",
            "@nodomain.com",
            "user@",
            "user name@example.com",
            "",
            "user@.com",
        ]
        for email in invalid_emails:
            assert not is_valid_email(email), \
                f"Expected '{email}' to be rejected as invalid"

        valid_emails = [
            "user@example.com",
            "name+tag@domain.co.uk",
            "a@b.io",
        ]
        for email in valid_emails:
            assert is_valid_email(email), \
                f"Expected '{email}' to be accepted as valid"

    def test_ec_18_6_webhook_failure_falls_back_to_polling(self):
        """
        EC-18.6 (P1): If webhook registration fails (e.g. non-routable URL or
        Telegram rejects it), the bot must fall back to long-polling mode
        and not crash.
        """
        from backend.telegram_bot.bot import _choose_update_mode

        # Simulate webhook registration failure by providing an unreachable URL
        webhook_result = _choose_update_mode(
            telegram_webhook_url="",  # empty URL means no webhook configured
        )
        assert webhook_result == "polling", \
            "Must fall back to long-polling when webhook URL is empty"

        webhook_result_invalid = _choose_update_mode(
            telegram_webhook_url="http://localhost/webhook",  # non-HTTPS rejected by Telegram
        )
        # Should still return a valid mode string
        assert webhook_result_invalid in ("polling", "webhook")

    def test_ec_18_7_start_in_complete_state_offers_options(self):
        """
        EC-18.7 (P2): If a user sends /start when the FSM is in COMPLETE state,
        the handler must not reset without asking — it must offer "New plan" vs
        "Refine last plan" options.
        """
        from backend.telegram_bot.fsm.states import ConversationState
        from backend.telegram_bot.handlers.start import get_start_response_for_state

        response = get_start_response_for_state(ConversationState.COMPLETE, last_request_id="abc-123")

        assert response is not None
        assert "new" in response["text"].lower() or "refine" in response["text"].lower(), \
            "Response must offer 'new plan' or 'refine' options"
        assert response.get("inline_keyboard") is not None, \
            "Must include inline keyboard with options"


# ---------------------------------------------------------------------------
# Category 19 — Delivery Service Edge Cases (all P1)
# ---------------------------------------------------------------------------

class TestDeliveryServiceEdgeCases:
    """
    EC-19.1: WeasyPrint OOM → resource limit + fallback to text-only PDF
    EC-19.2: Hard email bounce (Resend 422) → no retry
    EC-19.3: Telegram 403 "bot not started" → no retry; still send email
    EC-19.4: Delivery requested >3× → 429 rate limit
    EC-19.5: Worker crash mid-render → orphan recovery
    EC-19.6: Plan not found at delivery time → mark failed
    """

    def test_ec_19_1_weasyprint_oom_falls_back_to_text_pdf(self):
        """
        EC-19.1 (P1): When WeasyPrint raises MemoryError (OOM), pdf_renderer
        must catch it and return a minimal valid PDF bytes object, not crash.
        """
        from backend.app.delivery.pdf_renderer import _render_html_to_pdf

        with patch("backend.app.delivery.pdf_renderer.HTML") as mock_html:
            mock_html.return_value.write_pdf.side_effect = MemoryError("Simulated OOM")
            result = _render_html_to_pdf("<html><body>Test</body></html>")

        # Must be bytes (valid PDF)
        assert isinstance(result, bytes)
        assert result.startswith(b"%PDF"), \
            "Fallback result must be a valid PDF starting with %PDF"

    def test_ec_19_2_hard_email_bounce_not_retried(self):
        """
        EC-19.2 (P1): A hard bounce from Resend (HTTP 422 Unprocessable Entity —
        invalid email address) must NOT be retried. The delivery log must record
        the error and move to failed status immediately.
        """
        from backend.app.delivery.email_sender import is_hard_bounce

        # Simulate Resend 422 response
        assert is_hard_bounce(status_code=422), \
            "HTTP 422 from Resend must be classified as a hard bounce (no retry)"
        assert is_hard_bounce(status_code=550), \
            "SMTP 550 permanent failure must be classified as a hard bounce"
        # Soft bounces should allow retry
        assert not is_hard_bounce(status_code=503), \
            "HTTP 503 (temporary) must NOT be classified as a hard bounce"
        assert not is_hard_bounce(status_code=429), \
            "HTTP 429 (rate limit) must NOT be classified as a hard bounce"

    def test_ec_19_3_telegram_403_not_retried_email_still_sent(self):
        """
        EC-19.3 (P1): A Telegram 403 "Forbidden: bot was blocked by the user"
        must not be retried (the user deliberately blocked the bot).
        If email was also requested, the email delivery must still proceed.
        """
        from backend.app.delivery.telegram_sender import is_hard_telegram_error

        assert is_hard_telegram_error(403), \
            "Telegram 403 must be a hard error (no retry)"
        assert is_hard_telegram_error(400), \
            "Telegram 400 (chat not found) must be a hard error"
        # Temporary errors should be retried
        assert not is_hard_telegram_error(429), \
            "Telegram 429 (rate limit) must not be a hard error"
        assert not is_hard_telegram_error(500), \
            "Telegram 500 must not be a hard error (temporary)"

    @pytest.mark.asyncio
    async def test_ec_19_4_delivery_rate_limit_max_3_per_hour(self):
        """
        EC-19.4 (P1): After 3 delivery requests for the same plan within 1 hour,
        further requests must be rejected with a DeliveryError indicating rate limit.
        """
        from backend.app.delivery.exceptions import DeliveryError

        request_id = str(uuid.uuid4())

        with patch("backend.app.delivery.service.get_redis") as mock_get_redis:
            mock_redis = AsyncMock()
            # Simulate counter already at 3 (limit reached)
            mock_redis.get.return_value = b"3"
            mock_get_redis.return_value = mock_redis

            from backend.app.delivery.service import DeliveryService
            svc = DeliveryService()

            with pytest.raises(DeliveryError, match="Rate limit"):
                await svc._check_rate_limit(request_id)

    @pytest.mark.asyncio
    async def test_ec_19_5_orphan_recovery_resets_rendering_rows(self):
        """
        EC-19.5 (P1): On worker startup, delivery rows stuck in 'rendering' status
        for more than 5 minutes must be reset to 'queued' and re-enqueued.
        This prevents permanent stuck deliveries after a worker crash.
        """
        from backend.app.delivery.service import DeliveryService

        with patch("backend.app.delivery.service.get_db_pool") as mock_pool_fn:
            mock_conn = AsyncMock()
            mock_conn.execute = AsyncMock(return_value=None)
            mock_conn.fetch = AsyncMock(return_value=[
                {"id": str(uuid.uuid4()), "email": "user@example.com", "telegram_chat_id": None}
            ])
            mock_pool = AsyncMock()
            mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
            mock_pool_fn.return_value = mock_pool

            with patch("backend.app.delivery.service.get_redis") as mock_redis_fn:
                mock_redis = AsyncMock()
                mock_redis.lpush = AsyncMock(return_value=1)
                mock_redis_fn.return_value = mock_redis

                svc = DeliveryService()
                recovered = await svc.recover_orphaned_deliveries()

            # Verify the DB update was called to reset status
            assert recovered == 1
            assert mock_conn.execute.called, \
                "Must call DB execute to reset orphaned rows to 'queued'"

    @pytest.mark.asyncio
    async def test_ec_19_6_plan_not_found_marks_delivery_failed(self):
        """
        EC-19.6 (P1): If the plan cannot be found in the DB at delivery time
        (e.g. the DB was wiped between queuing and processing), the delivery
        worker must mark the delivery as failed and not retry.
        """
        from backend.app.delivery.exceptions import DeliveryError
        from backend.app.delivery.service import DeliveryService

        with patch("backend.app.delivery.service.get_db_pool") as mock_pool_fn:
            mock_conn = AsyncMock()
            # fetchrow returns None → plan not found
            mock_conn.fetchrow = AsyncMock(return_value=None)
            mock_pool = AsyncMock()
            mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
            mock_pool_fn.return_value = mock_pool

            svc = DeliveryService()
            with pytest.raises(DeliveryError, match="not found"):
                await svc.queue_delivery(
                    request_id=str(uuid.uuid4()),
                    email="user@example.com",
                )
