import asyncio

import pytest

from app import llm
from app.config import Settings
from app.cost_guard import BudgetExceededError, CostGuard
from tests.fakes import FailingClient, FakeClient, text_response

HAIKU = "claude-haiku-5-5"


@pytest.fixture
def guard(tmp_path):
    return CostGuard(tmp_path / "spend.json", 0.02, HAIKU)


def call(client, guard, **kwargs):
    return asyncio.run(
        llm.llm_call(client, guard, model=HAIKU, system="sys", messages=[{"role": "user", "content": "hi"}], **kwargs)
    )


def test_every_call_uses_minimal_settings(guard):
    client = FakeClient(text_response("Hello"))

    response, cost = call(client, guard)

    sent = client.calls[0]
    assert sent["model"] == HAIKU
    assert sent["max_tokens"] == 200
    assert sent["thinking"] == {"type": "disabled"}
    assert sent["output_config"] == {"effort": "low"}
    assert "tools" not in sent and "tool_choice" not in sent
    assert llm.text_of(response) == "Hello"
    assert cost == pytest.approx(guard.cost(500, 40))
    assert guard.spent() == pytest.approx(cost)


def test_tools_are_sent_with_tool_choice(guard):
    client = FakeClient(text_response("ok"))
    call(client, guard, tools=[{"name": "t"}], tool_choice={"type": "none"})
    assert client.calls[0]["tools"] == [{"name": "t"}]
    assert client.calls[0]["tool_choice"] == {"type": "none"}


def test_no_call_when_budget_is_spent(tmp_path):
    guard = CostGuard(tmp_path / "spend.json", 0.0, HAIKU)
    client = FakeClient(text_response("never sent"))
    with pytest.raises(BudgetExceededError):
        call(client, guard)
    assert client.calls == []


def test_failed_call_releases_its_reservation(tmp_path):
    guard = CostGuard(tmp_path / "spend.json", 0.0003, HAIKU)  # fits one worst case (~$0.0002), not two
    with pytest.raises(RuntimeError):
        call(FailingClient(), guard)
    assert guard.spent() == 0.0
    call(FakeClient(text_response("ok")), guard)  # fits only because the first reservation was released


def test_ollama_call_is_free_and_sends_no_tool_choice():
    client = FakeClient(text_response("Hola"))

    response, cost = call(client, None, tools=[{"name": "t"}], tool_choice={"type": "auto"})

    assert cost == 0.0
    assert client.calls[0]["tools"] == [{"name": "t"}]
    assert "tool_choice" not in client.calls[0]  # Ollama does not support it
    assert client.calls[0]["thinking"] == {"type": "disabled"}


def test_ollama_answer_only_round_sends_no_tools():
    client = FakeClient(text_response("Done."))
    call(client, None, tools=[{"name": "t"}], tool_choice={"type": "none"})
    assert "tools" not in client.calls[0] and "tool_choice" not in client.calls[0]


def test_provider_picks_client_and_guard(tmp_path):
    def settings(provider, model):
        return Settings(
            provider=provider, model=model, budget_usd=0.02, mcp_url="http://mcp",
            spend_file=tmp_path / "spend.json", redteam_hooks=False,
        )

    ollama = settings("ollama", "qwen3:4b")
    assert llm.make_guard(ollama) is None
    assert str(llm.make_client(ollama).base_url).startswith("http://localhost:11434")
    assert isinstance(llm.make_guard(settings("claude", HAIKU)), CostGuard)
