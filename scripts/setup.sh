#!/usr/bin/env bash
# One-command setup. Safe to re-run. Spends $0. Ollama mode (default) downloads the model once.
set -euo pipefail
cd "$(dirname "$0")/.."

ok()   { printf '✅ %s\n' "$1"; }
warn() { printf '⚠️  %s\n' "$1"; }
fail() { printf '❌ %s\n' "$1"; exit 1; }

command -v uv   >/dev/null || fail "uv is missing: brew install uv"
command -v node >/dev/null || fail "Node.js is missing: brew install node"
[ "$(node -p 'process.versions.node.split(".")[0]')" -ge 20 ] || fail "Node.js 20 or newer is required"
ok "uv and Node.js found"

[ -f .env ] || { cp .env.example .env; ok "Created .env (local Ollama model, \$0)"; }
env_value() { grep -E "^$1=" .env | tail -n 1 | cut -d= -f2- || true; }
provider="$(env_value LLM_PROVIDER)"; provider="${provider:-ollama}"

if [ "$provider" = "claude" ]; then
  [ -n "$(env_value ANTHROPIC_API_KEY)" ] || fail ".env: LLM_PROVIDER=claude needs ANTHROPIC_API_KEY"
  [ -n "$(env_value CLAUDE_MODEL)" ]      || fail ".env: LLM_PROVIDER=claude needs CLAUDE_MODEL"
  ok "Claude mode (paid, hard \$$(env_value BUDGET_USD) lifetime cap)"
else
  model="$(env_value OLLAMA_MODEL)"; model="${model:-qwen3:4b}"
  command -v ollama >/dev/null || fail "Ollama is missing: brew install ollama (or https://ollama.com/download), then start it"
  ollama list >/dev/null 2>&1  || fail "Ollama is installed but not running: open the Ollama app, or run: ollama serve"
  ollama pull "$model" >/dev/null && ok "Ollama model $model ready (local, \$0)"
fi

[ -z "${OPENAI_API_KEY:-}" ] || warn "OPENAI_API_KEY is set: promptfoo may grade with OpenAI (paid). Run: unset OPENAI_API_KEY"

uv sync --quiet && ok "Python dependencies installed"
npm install --silent --no-audit --no-fund && ok "promptfoo $(npx promptfoo --version) installed"

uv run python -m app.preflight
