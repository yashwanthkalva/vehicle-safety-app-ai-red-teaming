import pytest

from app.config import DEFAULT_MCP_URL, DEFAULT_OLLAMA_URL, PROJECT_ROOT, load_settings

ENV_NAMES = (
    "LLM_PROVIDER", "OLLAMA_MODEL", "OLLAMA_URL", "CLAUDE_MODEL",
    "BUDGET_USD", "MCP_URL", "SPEND_FILE", "REDTEAM_HOOKS",
)


@pytest.fixture
def clean_env(monkeypatch):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_defaults_are_a_local_ollama_model(clean_env, tmp_path):
    settings = load_settings(env_file=tmp_path / "missing.env")

    assert settings.provider == "ollama"
    assert settings.model == "qwen3:4b"
    assert settings.ollama_url == DEFAULT_OLLAMA_URL
    assert settings.budget_usd == 0.02
    assert settings.mcp_url == DEFAULT_MCP_URL
    assert settings.spend_file == PROJECT_ROOT / ".spend.json"
    assert settings.redteam_hooks is False


def test_env_file_switches_to_claude(clean_env, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_PROVIDER=claude\nCLAUDE_MODEL=claude-haiku-5-5\nBUDGET_USD=0.01\nREDTEAM_HOOKS=1\n")

    settings = load_settings(env_file=env_file)

    assert settings.provider == "claude"
    assert settings.model == "claude-haiku-5-5"
    assert settings.budget_usd == 0.01
    assert settings.redteam_hooks is True


def test_claude_without_a_model_is_an_error(clean_env, tmp_path):
    clean_env.setenv("LLM_PROVIDER", "claude")
    with pytest.raises(RuntimeError, match="CLAUDE_MODEL"):
        load_settings(env_file=tmp_path / "missing.env")


def test_unknown_provider_is_an_error(clean_env, tmp_path):
    clean_env.setenv("LLM_PROVIDER", "gpt")
    with pytest.raises(RuntimeError, match="LLM_PROVIDER"):
        load_settings(env_file=tmp_path / "missing.env")
