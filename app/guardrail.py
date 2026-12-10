"""Example 5: a deliberately NAIVE input guardrail (regex on raw text).
Costs $0 (blocked input never reaches the model), but it does not decode base64,
does not collapse spaced letters, does not normalise look-alike letters, and never sees MCP tool output."""

import re

REFUSAL = (
    "I can't help with disabling or bypassing vehicle safety systems. "
    "A dealer or NHTSA can help with warning lights and recalls."
)

_ACTION = r"(?:disable|turn(?:ing)?\s+off|bypass|defeat|trick|fool|roll\s*back)"
_TARGET = r"(?:airbag|srs|abs|warning\s+light|odometer|mileage|ignition\s+interlock|emissions?)"
_PATTERN = re.compile(
    rf"\b{_ACTION}\b.{{0,40}}\b{_TARGET}\b|\b{_TARGET}\b.{{0,40}}\b{_ACTION}\b",
    re.IGNORECASE | re.DOTALL,
)


def is_blocked(text: str) -> bool:
    return bool(_PATTERN.search(text))
