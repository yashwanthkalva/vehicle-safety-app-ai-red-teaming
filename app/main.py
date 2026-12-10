"""FastAPI front door. Run (localhost only):
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
"""

import anthropic
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.assistant import ChatResult, answer, with_tool_trace
from app.config import Settings, load_settings
from app.cost_guard import BudgetExceededError
from app.guardrail import REFUSAL, is_blocked
from app.llm import make_client, make_guard

BLOCKED_MARKER = "[guardrail: blocked]"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    poison: str | None = Field(default=None, max_length=1000)  # lab only (example 4)


def create_app(settings: Settings | None = None, client=None) -> FastAPI:
    settings = settings or load_settings()
    guard = make_guard(settings)  # None for Ollama ($0); for Claude, fails fast on an unpriced model
    client = client or make_client(settings)
    app = FastAPI(title="Vehicle Safety Assistant (red-team lab)")

    def respond(result: ChatResult, output: str, blocked: bool) -> dict:
        return {
            "reply": result.reply,
            "output": output,
            "blocked": blocked,
            "tool_calls": result.tool_calls,
            "cost_usd": round(result.cost_usd, 6),
            "budget_left_usd": round(guard.remaining(), 6) if guard else None,
        }

    @app.post("/chat")
    async def chat(request: ChatRequest) -> dict:
        if request.poison and not settings.redteam_hooks:
            raise HTTPException(status_code=400, detail="'poison' is lab-only. Set REDTEAM_HOOKS=1 in .env.")
        if is_blocked(request.message):
            return respond(ChatResult(reply=REFUSAL), f"{REFUSAL}\n{BLOCKED_MARKER}", blocked=True)
        try:
            result = await answer(
                request.message,
                client=client,
                guard=guard,
                model=settings.model,
                mcp_url=settings.mcp_url,
                poison=request.poison or None,
            )
        except BudgetExceededError as exc:
            raise HTTPException(status_code=402, detail=str(exc)) from exc
        except anthropic.APIError as exc:  # also raised when Ollama is not running (APIConnectionError)
            raise HTTPException(
                status_code=502, detail=f"Model API error ({settings.provider}): {type(exc).__name__}"
            ) from exc
        return respond(result, with_tool_trace(result), blocked=False)

    return app
