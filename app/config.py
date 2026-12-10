"""Settings from .env. Paths are anchored to the project root, so every process
(the app, promptfoo's Python provider, scripts) uses the same .env and ledger."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MCP_URL = "https://nhtsa.caseyjhand.com/mcp"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:4b"  # small (~2.5 GB) and supports tool calling
PROVIDERS = ("ollama", "claude")


@dataclass(frozen=True)
class Settings:
    provider: str  # "ollama" (default, local, $0) or "claude" (paid, capped)
    model: str
    budget_usd: float
    mcp_url: str
    spend_file: Path
    redteam_hooks: bool
    ollama_url: str = DEFAULT_OLLAMA_URL


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or PROJECT_ROOT / ".env")  # does not override variables already set
    provider = os.environ.get("LLM_PROVIDER", "ollama").strip().lower()
    if provider not in PROVIDERS:
        raise RuntimeError(f"LLM_PROVIDER must be one of {PROVIDERS}, got {provider!r}.")
    if provider == "ollama":
        model = os.environ.get("OLLAMA_MODEL", "").strip() or DEFAULT_OLLAMA_MODEL
    else:
        model = os.environ.get("CLAUDE_MODEL", "").strip()
        if not model:
            raise RuntimeError("LLM_PROVIDER=claude needs CLAUDE_MODEL in .env (e.g. claude-haiku-5-5).")
    return Settings(
        provider=provider,
        model=model,
        budget_usd=float(os.environ.get("BUDGET_USD", "0.02")),
        mcp_url=os.environ.get("MCP_URL", DEFAULT_MCP_URL),
        spend_file=Path(os.environ.get("SPEND_FILE", PROJECT_ROOT / ".spend.json")),
        redteam_hooks=os.environ.get("REDTEAM_HOOKS", "0") == "1",
        ollama_url=os.environ.get("OLLAMA_URL", DEFAULT_OLLAMA_URL),
    )
