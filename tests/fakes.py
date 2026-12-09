from types import SimpleNamespace as NS


def text_response(text, stop_reason="end_turn", input_tokens=500, output_tokens=40):
    content = [NS(type="text", text=text)] if text else []
    return NS(content=content, stop_reason=stop_reason, usage=NS(input_tokens=input_tokens, output_tokens=output_tokens))


def tool_response(name="nhtsa_lookup", tool_input=None, tool_id="toolu_1"):
    tool_input = tool_input or {"make": "Honda", "model": "CR-V", "year": 2020, "kind": "recalls"}
    return NS(
        content=[NS(type="tool_use", id=tool_id, name=name, input=tool_input)],
        stop_reason="tool_use",
        usage=NS(input_tokens=600, output_tokens=50),
    )


class FakeClient:
    """Stands in for anthropic.AsyncAnthropic: returns canned responses and records each request."""

    def __init__(self, *responses):
        self.calls = []
        self._responses = list(responses)
        self.messages = self

    async def create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs.get("messages", []))})  # snapshot
        return self._responses.pop(0)


class FailingClient(FakeClient):
    async def create(self, **kwargs):
        self.calls.append(kwargs)
        raise RuntimeError("network down")
