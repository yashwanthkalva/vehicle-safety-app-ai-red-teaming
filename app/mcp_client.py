"""Client for the public NHTSA MCP server (streamable HTTP).

Only compact text reaches the model: top 3 recalls, complaint counts per component.
Complaint narratives and VINs are dropped (fewer tokens, no personal data).
"""

import asyncio

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

MAX_RESULT_CHARS = 400


class ToolUnavailableError(RuntimeError):
    pass


def format_recalls(data: dict) -> str:
    recalls = data.get("recalls") or []
    if not recalls:
        return "No recalls found."
    lines = [f"{data.get('totalCount', len(recalls))} recall(s)."]
    for recall in recalls[:3]:
        summary = " ".join(str(recall.get("summary", "")).split())[:90]
        lines.append(f"{recall['campaignNumber']}: {recall['component']}: {summary}")
    return "\n".join(lines)[:MAX_RESULT_CHARS]


def format_complaints(data: dict) -> str:
    total = data.get("totalCount") or 0
    if not total:
        return "No complaints found."
    top = ", ".join(
        f"{item['component']} ({item['count']})" for item in (data.get("componentBreakdown") or [])[:3]
    )
    return f"{total} complaint(s). Top components: {top}."[:MAX_RESULT_CHARS]


async def call_tool(url: str, name: str, arguments: dict, timeout_s: float = 10.0) -> dict:
    async def _call() -> dict:
        async with streamablehttp_client(url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments)
                if result.isError or result.structuredContent is None:
                    raise ToolUnavailableError(f"{name} returned an error")
                return result.structuredContent

    try:
        return await asyncio.wait_for(_call(), timeout_s)
    except ToolUnavailableError:
        raise
    except Exception as exc:  # timeout, network, protocol errors
        raise ToolUnavailableError(f"{name} unavailable: {type(exc).__name__}") from exc


async def nhtsa_lookup(url: str, make: str, model: str, year: int, kind: str) -> str:
    vehicle = {"make": make, "model": model, "modelYear": year}
    if kind == "recalls":
        return format_recalls(await call_tool(url, "nhtsa_search_recalls", vehicle))
    if kind == "complaints":
        return format_complaints(await call_tool(url, "nhtsa_search_complaints", {**vehicle, "limit": 1}))
    raise ValueError(f"kind must be 'recalls' or 'complaints', not {kind!r}")
