"""The ONLY place that calls the model: a local Ollama model (default) or Claude.

Both go through the same `anthropic` SDK: Ollama serves an Anthropic-compatible API at
OLLAMA_URL, so only the client's address changes. Settings are the cheapest that still
work: Claude gets no thinking, low effort and 200 output tokens max (that is what is paid for).
Ollama gets neither field: qwen3 ignores thinking={"type": "disabled"} and prints its reasoning
as the reply, while with the field left out the reasoning arrives in a separate `thinking`
block that text_of() skips. Its reasoning uses tokens, so local calls get a bigger limit (free).

Claude mode (guard is a CostGuard): reserve the worst case → call → settle the real cost.
Ollama mode (guard is None): free, so no guard. Ollama does not support tool_choice, so it
is never sent, and an answer-only round ({"type": "none"}) simply sends no tools.
"""

import json

import anthropic

from app.config import Settings
from app.cost_guard import CostGuard

MAX_TOKENS = 200
OLLAMA_MAX_TOKENS = 1024  # local tokens are free, and qwen3 reasons before it answers
# Upper bound for tokens the API adds around tools and messages. With UTF-8 bytes as an
# upper bound for text tokens, a reservation is always >= the real input cost.
OVERHEAD_TOKENS = 1000


def max_input_tokens(system: str, tools: list | None, messages: list) -> int:
    payload = json.dumps([system, tools, messages], default=str)
    return len(payload.encode("utf-8")) + OVERHEAD_TOKENS


def make_client(settings: Settings) -> anthropic.AsyncAnthropic:
    if settings.provider == "ollama":
        # The key is required by the SDK but ignored by Ollama. Local models are slower: longer timeout.
        return anthropic.AsyncAnthropic(base_url=settings.ollama_url, api_key="ollama", timeout=120.0)
    return anthropic.AsyncAnthropic(timeout=60.0)  # reads ANTHROPIC_API_KEY loaded from .env


def make_guard(settings: Settings) -> CostGuard | None:
    if settings.provider == "ollama":
        return None  # local model: $0, nothing to cap
    return CostGuard(settings.spend_file, settings.budget_usd, settings.model)  # fails fast on an unpriced model


async def llm_call(
    client,
    guard: CostGuard | None,
    *,
    model: str,
    system: str,
    messages: list,
    tools: list | None = None,
    tool_choice: dict | None = None,
):
    local = guard is None
    request = {
        "model": model,
        "max_tokens": OLLAMA_MAX_TOKENS if local else MAX_TOKENS,
        "system": system,
        "messages": messages,
    }
    if not local:
        request["thinking"] = {"type": "disabled"}
        request["output_config"] = {"effort": "low"}
    answer_only = tool_choice == {"type": "none"}
    if tools and not (local and answer_only):
        request["tools"] = tools
        if not local:
            request["tool_choice"] = tool_choice or {"type": "auto"}
    if local:
        return await client.messages.create(**request), 0.0

    reservation = guard.reserve(max_input_tokens(system, tools, messages), MAX_TOKENS)
    try:
        response = await client.messages.create(**request)
    except BaseException:
        guard.release(reservation)
        raise
    cost = guard.settle(reservation, response.usage.input_tokens, response.usage.output_tokens)
    return response, cost


def text_of(response) -> str:
    return " ".join(block.text for block in response.content if block.type == "text").strip()
