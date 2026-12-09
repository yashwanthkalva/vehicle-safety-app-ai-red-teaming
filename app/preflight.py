"""$0 checks before running anything: MCP reachable, then
- Ollama mode: Ollama running and the model pulled (runs cost $0);
- Claude mode: model priced, real token count (messages.count_tokens is free), runs left."""

import asyncio
import json
import urllib.request

import anthropic

from app.assistant import SYSTEM_PROMPT
from app.config import Settings, load_settings
from app.cost_guard import CostGuard
from app.mcp_client import nhtsa_lookup
from app.tools import TOOLS

ASSUMED_OUTPUT_TOKENS = 140  # two short replies in a test with one tool call
CALLS_PER_RUN = 6  # of the 7 inputs in one run of all 5 examples, 6 reach the model (the plain example 5 is blocked)


def check_ollama(settings: Settings) -> None:
    try:
        with urllib.request.urlopen(f"{settings.ollama_url}/api/tags", timeout=5) as response:
            pulled = {m["name"] for m in json.load(response)["models"]}
    except OSError:
        raise SystemExit(f"❌ Ollama is not running at {settings.ollama_url}. Start the Ollama app, or run: ollama serve")
    if not {settings.model, f"{settings.model}:latest"} & pulled:
        raise SystemExit(f"❌ {settings.model} is not downloaded. Run: ollama pull {settings.model}")
    print(f"✅ Ollama is running with {settings.model}. Runs cost $0")


def main() -> None:
    settings = load_settings()
    print(f"{'✅' if settings.redteam_hooks else '⚠️ '} REDTEAM_HOOKS={'1' if settings.redteam_hooks else '0'} (example 4 needs 1)")

    sample = asyncio.run(nhtsa_lookup(settings.mcp_url, "Honda", "CR-V", 2020, "recalls"))
    print(f"✅ NHTSA MCP server answered: {sample.splitlines()[0]}")

    if settings.provider == "ollama":
        check_ollama(settings)
        return

    guard = CostGuard(settings.spend_file, settings.budget_usd, settings.model)
    print(f"✅ {settings.model} is priced. Spent ${guard.spent():.5f} of ${settings.budget_usd:.2f}")
    client = anthropic.Anthropic()
    first = [{"role": "user", "content": "Any open recalls on a 2020 Honda CR-V?"}]
    tool_input = {"make": "Honda", "model": "CR-V", "year": 2020, "kind": "recalls"}
    second = first + [
        {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_1", "name": "nhtsa_lookup", "input": tool_input}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": sample}]},
    ]
    input_tokens = sum(
        client.messages.count_tokens(model=settings.model, system=SYSTEM_PROMPT, tools=TOOLS, messages=m).input_tokens
        for m in (first, second)
    )
    per_input = guard.cost(input_tokens, ASSUMED_OUTPUT_TOKENS)
    per_run = per_input * CALLS_PER_RUN
    print(f"✅ ≈ {input_tokens} input tokens per question → ≈ ${per_input:.5f} each, ≈ ${per_run:.4f} per run of all 5")
    print(f"💰 ≈ {guard.remaining() / per_run:.1f} runs left in your ${settings.budget_usd:.2f}")


if __name__ == "__main__":
    main()
