"""
Thin wrapper around the Groq SDK.
All agents call this rather than importing groq directly,
so provider can be swapped without touching agent code.

Cost ceiling: when a request-scoped cost tracker (set via set_cost_context) reaches
90% of the configured ceiling, subsequent calls automatically downgrade to the fast
model. At 100% they are skipped with a CostCeilingExceeded exception.
"""

import asyncio
import json
import time
import logging
from contextvars import ContextVar
from typing import Any, Optional

from groq import (
    AsyncGroq,
    RateLimitError as GroqRateLimitError,
    APIConnectionError as GroqConnectionError,
    APITimeoutError as GroqTimeoutError,
    AuthenticationError as GroqAuthError,
)

from app.config import get_settings

logger = logging.getLogger(__name__)

_groq: Optional[AsyncGroq] = None

# Request-scoped cost tracking (mutable list so ContextVar identity stays stable)
_cost_tracker: ContextVar[Optional[list[float]]] = ContextVar("_cost_tracker", default=None)
_cost_ceiling: ContextVar[float] = ContextVar("_cost_ceiling", default=1.20)


class CostCeilingExceeded(RuntimeError):
    pass


def set_cost_context(ceiling_usd: float) -> list[float]:
    """Set up per-request cost tracking. Returns the mutable [running_total] list."""
    tracker: list[float] = [0.0]
    _cost_tracker.set(tracker)
    _cost_ceiling.set(ceiling_usd)
    return tracker


def get_running_cost() -> float:
    tracker = _cost_tracker.get(None)
    return tracker[0] if tracker else 0.0


def _get_groq() -> AsyncGroq:
    global _groq
    if _groq is None:
        _groq = AsyncGroq(api_key=get_settings().groq_api_key)
    return _groq


async def _cerebras_call(
    messages: list[dict],
    model: str,
    temperature: float,
    max_tokens: int,
    response_format: Optional[dict],
) -> tuple[str, dict]:
    """Fallback: Cerebras OpenAI-compatible endpoint."""
    import re as _re
    import httpx as _httpx
    settings = get_settings()
    t0 = time.monotonic()
    # Both Cerebras models (gpt-oss-120b, zai-glm-4.7) are reasoning models.
    # Without guidance they burn the entire token budget on internal thinking.
    json_guard = (
        "You are a precise JSON API. Output ONLY valid JSON. "
        "Do not include reasoning, <think> blocks, markdown, explanations, or preamble."
    )
    messages = [dict(message) for message in messages]
    if messages and messages[0].get("role") == "system":
        messages[0]["content"] = f"{json_guard}\n\n{messages[0].get('content', '')}"
    else:
        messages.insert(0, {"role": "system", "content": json_guard})

    # Injecting a no-reasoning system prompt + temperature=0 cuts overhead to ~20 tokens.
    if not messages or messages[0].get("role") != "system":
        messages = [
            {"role": "system", "content": "You are a precise JSON API. Output ONLY valid JSON — no thinking, no explanation, no preamble."},
            *messages,
        ]
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0,  # temperature=0 further suppresses reasoning loops
        "max_tokens": max_tokens,
    }
    if response_format:
        payload["response_format"] = response_format
    async with _httpx.AsyncClient(timeout=180) as http:
        for _attempt in range(4):  # up to 3 retries on 429
            resp = await http.post(
                "https://api.cerebras.ai/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.cerebras_api_key}"},
                json=payload,
            )
            if resp.status_code == 429 and _attempt < 3:
                wait_s = 15 * (2 ** _attempt)  # 15s, 30s, 60s
                logger.warning("Cerebras 429 — waiting %ds (retry %d/3)", wait_s, _attempt + 1)
                await asyncio.sleep(wait_s)
                continue
            resp.raise_for_status()
            break
    elapsed_ms = int((time.monotonic() - t0) * 1000)
    data = resp.json()
    content = data["choices"][0]["message"]["content"] or ""
    # Strip <think>...</think> reasoning blocks that reasoning models prepend to output
    content = _re.sub(r"<think>[\s\S]*?</think>\s*", "", content, flags=_re.IGNORECASE).strip()
    usage = data.get("usage", {})
    return content, {
        "input_tokens": usage.get("prompt_tokens", 0),
        "output_tokens": usage.get("completion_tokens", 0),
        "cost_usd": 0.0,
        "elapsed_ms": elapsed_ms,
        "model": model,
    }



async def llm_call(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: float = 0.1,
    max_tokens: int = 4096,
    response_format: Optional[dict] = None,
) -> tuple[str, dict]:
    """
    Returns (content_str, usage_dict).
    usage_dict has keys: input_tokens, output_tokens, cost_usd.

    Cost ceiling enforcement (via set_cost_context):
    - ≥ 90% ceiling: downgrade to fast model
    - ≥ 100% ceiling: raise CostCeilingExceeded
    """
    settings = get_settings()
    if model is None:
        model = settings.groq_model_frontier

    # Cost ceiling check
    tracker = _cost_tracker.get(None)
    ceiling = _cost_ceiling.get(settings.max_cost_per_request_usd)
    if tracker is not None:
        running = tracker[0]
        if running >= ceiling:
            raise CostCeilingExceeded(
                f"Cost ceiling ${ceiling:.2f} reached (running: ${running:.4f})"
            )
        if running >= ceiling * 0.9 and model == settings.groq_model_frontier:
            logger.warning(
                "Cost %.4f USD at 90%% of ceiling %.2f — downgrading to fast model",
                running, ceiling,
            )
            model = settings.groq_model_fast

    client = _get_groq()
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if response_format:
        kwargs["response_format"] = response_format

    t0 = time.monotonic()
    try:
        resp = await client.chat.completions.create(**kwargs)
    except (GroqRateLimitError, GroqConnectionError, GroqTimeoutError, GroqAuthError) as exc:
        settings2 = get_settings()
        if settings2.cerebras_api_key:
            logger.warning(
                "Groq unavailable (%s) — falling back to Cerebras %s",
                type(exc).__name__, settings2.cerebras_model,
            )
            return await _cerebras_call(
                messages, settings2.cerebras_model, temperature, max_tokens, response_format
            )
        logger.error("Groq failed and no CEREBRAS_API_KEY configured: %s", exc)
        raise
    except Exception as exc:
        logger.error("LLM call failed: %s", exc)
        raise

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    content = resp.choices[0].message.content or ""

    usage = resp.usage
    # Groq pricing is roughly $0.05 / 1M input tokens, $0.08 / 1M output tokens
    input_tokens = usage.prompt_tokens if usage else 0
    output_tokens = usage.completion_tokens if usage else 0
    cost_usd = (input_tokens * 0.05 + output_tokens * 0.08) / 1_000_000

    # Accumulate cost into request-scoped tracker
    if tracker is not None:
        tracker[0] += cost_usd

    return content, {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost_usd,
        "elapsed_ms": elapsed_ms,
        "model": model,
    }


async def llm_json_call(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: float = 0.1,
    max_tokens: int = 4096,
) -> tuple[Any, dict]:
    """Call LLM and parse JSON from the response."""
    content, usage = await llm_call(
        messages=messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    # Extract JSON from markdown code blocks if present
    text = content.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        # Try to find the first JSON object or array
        import re
        m = re.search(r"(\{[\s\S]+\}|\[[\s\S]+\])", text)
        if m:
            parsed = json.loads(m.group(1))
        else:
            raise ValueError(f"Could not parse JSON from LLM response: {text[:200]}")
    return parsed, usage
