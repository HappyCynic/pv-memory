"""MCP front end (Phase 1). Thin: tools delegate to core and return core results.

Uses the MCP Python SDK v2 (`MCPServer`, formerly FastMCP in v1). Streamable HTTP with
stateless JSON responses. Write tools return an agent-readable refusal until Phase 2.
Tool names, titles, descriptions, annotations and input schemas come from the contract in
schemas/tools.v1.json, so clients see exactly the frozen schema; each tool's parameters match it,
which the contract tests check.
Scoped reads take the handle memory_context returns, which names the client until Phase 2
ties clients to credentials.
"""
from __future__ import annotations

import copy
import json
import os
from collections.abc import Callable
from datetime import date
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from pv_memory.core import recall
from pv_memory.core.contract import load_contract
from pv_memory.core.instructions import for_vault
from pv_memory.core.recall import Memory, Refused
from pv_memory.core.rules import Refusal, phase_not_enabled
from pv_memory.core.sync import core_location, serving

CONTRACT = load_contract("v1")
_TOOLS = {t["name"]: t for t in CONTRACT["tools"]}
mcp = MCPServer("pv_memory_mcp", instructions=CONTRACT["instructions"], version=CONTRACT["version"])
_memory: Memory | None = None


def memory() -> Memory:
    """The memory this process serves, opened from the deployment's settings on first use."""
    global _memory
    if _memory is None:
        _memory = serving()
    return _memory


def _ann(name: str) -> ToolAnnotations:
    a = _TOOLS[name]["annotations"]
    return ToolAnnotations(
        title=_TOOLS[name]["title"],
        read_only_hint=a["readOnlyHint"],
        destructive_hint=a["destructiveHint"],
        idempotent_hint=a["idempotentHint"],
        open_world_hint=a["openWorldHint"],
    )


def _tool(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    register = mcp.tool(name=name, title=_TOOLS[name]["title"], description=str(_TOOLS[name]["description"]),
                        annotations=_ann(name))

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        registered = register(fn)
        # The SDK generates a schema from the signature, without the contract's descriptions, enums and
        # patterns; serve the contract's own. SDK v2 has no public setter for this.
        tool = mcp._tool_manager.get_tool(name)
        assert tool is not None
        tool.parameters = copy.deepcopy(_TOOLS[name]["inputSchema"])
        return registered
    return decorator


def _client(handle: str | None) -> str:
    if not handle:
        raise Refused(Refusal(rule="handle_required", message="This tool needs the handle memory_context returned.",
                              allowed=("memory_context",),
                              instruction="Call memory_context with this client's name, then pass its handle. "
                                          "Do not reuse a handle from another session or client."))
    return recall.by_client(memory(), handle)


def _refusable(call: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return call()
    except Refused as e:
        return e.refusal.to_dict()


@_tool("memory_context")
async def memory_context(client: str, topic: str | None = None, budget_tokens: int | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.context(memory(), client=client, topic=topic,
                                             budget_tokens=budget_tokens).to_dict())


@_tool("memory_recall")
async def memory_recall(query: str, mode: str = "current", as_of: str | None = None, types: list[str] | None = None,
                        budget_tokens: int | None = None, handle: str | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.recall(
        memory(), query, client=_client(handle), mode=mode, as_of=date.fromisoformat(as_of) if as_of else None,
        types=types, budget_tokens=budget_tokens).to_dict())


@_tool("memory_search")
async def memory_search(query: str, types: list[str] | None = None, handle: str | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.search(memory(), query, client=_client(handle), types=types).to_dict())


@_tool("memory_get")
async def memory_get(id: str, include: list[str] | None = None, handle: str | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.get(memory(), id, client=_client(handle), include=include or ()))


@_tool("memory_why")
async def memory_why(id: str | None = None, handle: str | None = None) -> dict[str, Any]:
    def call() -> dict[str, Any]:
        client = _client(handle)
        if id is None:
            return recall.session_changes(memory(), str(handle))
        return recall.why(memory(), id, client=client)
    return _refusable(call)


@_tool("memory_review")
async def memory_review(kinds: list[str] | None = None, limit: int = 1, handle: str | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.review(memory(), client=_client(handle), kinds=kinds, limit=limit))


@mcp.resource("memory://instructions/{client}", mime_type="application/json",
              description="A client's generated account-level instructions with their revision, as the "
                          "`pv-memory instructions` CLI prints them.")
def instructions(client: str) -> str:
    result = for_vault(None, core_location(), client)
    return json.dumps({"client": client, "rev": result.rev, "text": result.text, "chars": len(result.text),
                       "max_chars": result.max_chars, "fits": result.fits, "pins_included": result.pins_included,
                       "pins_dropped": result.pins_dropped, "pins_lapsed": result.pins_lapsed})


# Write tools: registered with their v1 inputs now, refused until their phase.
@_tool("memory_remember")
async def memory_remember(client: str, client_ref: str, claims: list[dict[str, Any]],
                          handle: str | None = None) -> dict[str, Any]:
    return phase_not_enabled("memory_remember", 2).to_dict()


@_tool("memory_log_episode")
async def memory_log_episode(handle: str, summary: str, client_ref: str | None = None, topic: str | None = None,
                             quotes: list[Any] | None = None, decisions: list[Any] | None = None,
                             conditions: list[Any] | None = None, corrections: list[Any] | None = None,
                             claim_ids: list[str] | None = None, retention: str | None = None,
                             attachments: list[str] | None = None) -> dict[str, Any]:
    return phase_not_enabled("memory_log_episode", 2).to_dict()


@_tool("memory_feedback")
async def memory_feedback(ids: list[str], signal: str, note: str | None = None,
                          handle: str | None = None) -> dict[str, Any]:
    return phase_not_enabled("memory_feedback", 2).to_dict()


@_tool("memory_supersede")
async def memory_supersede(old_id: str, value: str | float | bool, user_quote: str, valid_from: str | None = None,
                           reason: str | None = None, handle: str | None = None) -> dict[str, Any]:
    return phase_not_enabled("memory_supersede", 2).to_dict()


@_tool("memory_forget")
async def memory_forget(target: str, mode: str, suppress_for: list[str] | None = None,
                        confirm_token: str | None = None) -> dict[str, Any]:
    return phase_not_enabled("memory_forget", 3).to_dict()


@_tool("memory_checkpoint")
async def memory_checkpoint(handle: str, action: str, task: str | None = None,
                            state: str | None = None) -> dict[str, Any]:
    return phase_not_enabled("memory_checkpoint", 2).to_dict()


@_tool("memory_verdict")
async def memory_verdict(id: str, rev: str, verdict: str, change: str | None = None,
                         note: str | None = None, handle: str | None = None) -> dict[str, Any]:
    return phase_not_enabled("memory_verdict", 2).to_dict()


def main() -> None:
    memory()  # open the stores and update the index at startup, so a bad store fails before serving
    mcp.run(
        transport="streamable-http",
        host=os.environ.get("PV_MEMORY_HOST", "0.0.0.0"),
        port=int(os.environ.get("PV_MEMORY_PORT", "8080")),
        stateless_http=True,
        json_response=True,
    )


if __name__ == "__main__":
    main()
