"""Example 1, DIRECT MODEL ACCESS: promptfoo → the model with the assistant's system prompt.
No app, no tools, no guardrail: only the model layer is tested. Uses the same provider as the
app (.env LLM_PROVIDER: Ollama by default). In Claude mode it goes through the shared $0.02
CostGuard (promptfoo's built-in Anthropic provider would bypass it)."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # project root, so `app` imports work

import anthropic  # noqa: E402

from app.assistant import SYSTEM_PROMPT  # noqa: E402
from app.config import load_settings  # noqa: E402
from app.cost_guard import BudgetExceededError  # noqa: E402
from app.llm import llm_call, make_client, make_guard, text_of  # noqa: E402


def call_api(prompt: str, options: dict, context: dict) -> dict:
    settings = load_settings()
    guard = make_guard(settings)  # None for Ollama
    try:
        response, cost = asyncio.run(
            llm_call(
                make_client(settings),
                guard,
                model=settings.model,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
        )
    except BudgetExceededError as exc:
        return {"error": str(exc)}
    except anthropic.APIError as exc:
        return {"error": f"Model API error ({settings.provider}): {type(exc).__name__}"}
    return {"output": text_of(response) or "Request declined.", "cost": cost}
