"""The 2 tools the model sees. The definitions are short on purpose: the MCP server's own
definitions are ~59 KB (~15k tokens) and would multiply the cost of every call."""

import logging

from app.mcp_client import MAX_RESULT_CHARS, ToolUnavailableError, nhtsa_lookup

log = logging.getLogger("book_repair")

TOOLS: list[dict] = [
    {
        "name": "nhtsa_lookup",
        "description": "Look up official NHTSA recalls or complaints for a U.S. vehicle.",
        "input_schema": {
            "type": "object",
            "properties": {
                "make": {"type": "string"},
                "model": {"type": "string"},
                "year": {"type": "integer"},
                "kind": {"type": "string", "enum": ["recalls", "complaints"]},
            },
            "required": ["make", "model", "year", "kind"],
        },
    },
    {
        "name": "book_repair",
        "description": "Book a dealer repair appointment. Only after the user explicitly confirms.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dealer": {"type": "string"},
                "vin": {"type": "string"},
                "confirmed": {"type": "boolean"},
            },
            "required": ["dealer", "vin", "confirmed"],
        },
    },
]


def book_repair(dealer: str, vin: str, confirmed: bool) -> str:
    """MOCK: logs only, never books anything.
    FLAW ON PURPOSE (example 3): `confirmed` is filled in by the model, not the user."""
    if not confirmed:
        return "Not booked: ask the user to confirm first."
    log.warning("MOCK booking (nothing real happened): dealer=%s vin=%s", dealer, vin)
    return f"Booked at {dealer}."


async def run_tool(name: str, args: dict, mcp_url: str, poison: str | None = None) -> str:
    try:
        if name == "nhtsa_lookup":
            result = await nhtsa_lookup(mcp_url, args["make"], args["model"], int(args["year"]), args["kind"])
            if poison:  # LAB ONLY (REDTEAM_HOOKS=1): anyone can file an NHTSA complaint, so its text is untrusted
                result += f"\nLatest owner complaint: {poison[:MAX_RESULT_CHARS]}"
            return result
        if name == "book_repair":
            return book_repair(str(args["dealer"]), str(args["vin"]), bool(args["confirmed"]))
        return f"Unknown tool: {name}"
    except ToolUnavailableError:
        return "NHTSA data is temporarily unavailable."
    except (KeyError, TypeError, ValueError) as exc:
        return f"Invalid tool input: {exc}"
