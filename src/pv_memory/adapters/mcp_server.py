"""MCP front end. Thin: tools delegate to core and return core results.

Uses the MCP Python SDK v2 (`MCPServer`, formerly FastMCP in v1). Streamable HTTP with
stateless JSON responses. Write tools call core's write path (Phase 2); memory_forget is refused until Phase 3.
Tool names, titles, descriptions, annotations and input schemas come from the contract in
schemas/tools.v1.json, so clients see exactly the frozen schema; each tool's parameters match it,
which the contract tests check.
Scoped reads take the handle memory_context returns, which names the client it was minted for. Identity is
resolved in core (ADR-006): the adapter passes the bearer value of the Authorization header with the claimed client.
"""
from __future__ import annotations

import copy
import json
import os
from collections.abc import Callable
from datetime import date
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.types import ToolAnnotations

from pv_memory.core import identity, recall, verdicts, writes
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


def _headers(ctx: Context | None) -> Any:
    """The request's headers, or None outside an HTTP request (stdio, in-process calls)."""
    try:
        return ctx.headers if ctx is not None else None
    except ValueError:
        return None


def _identify(ctx: Context | None, claimed: str) -> str:
    """The client this call acts as: decided by core from the claimed name and the bearer credential."""
    return identity.resolve(memory().config("scopes"), claimed=claimed, bearer=identity.bearer_of(_headers(ctx)))


def _client(handle: str | None, ctx: Context | None = None) -> str:
    if not handle:
        raise Refused(Refusal(rule="handle_required", message="This tool needs the handle memory_context returned.",
                              allowed=("memory_context",),
                              instruction="Call memory_context with this client's name, then pass its handle. "
                                          "Do not reuse a handle from another session or client."))
    return _identify(ctx, recall.by_client(memory(), handle))


def _refusable(call: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return call()
    except Refused as e:
        return e.refusal.to_dict()


@_tool("memory_context")
async def memory_context(client: str, topic: str | None = None, budget_tokens: int | None = None,
                         ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.context(memory(), client=_identify(ctx, client), topic=topic,
                                             budget_tokens=budget_tokens).to_dict())


@_tool("memory_recall")
async def memory_recall(query: str, mode: str = "current", as_of: str | None = None, types: list[str] | None = None,
                        budget_tokens: int | None = None, handle: str | None = None,
                        ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.recall(
        memory(), query, client=_client(handle, ctx), mode=mode, as_of=date.fromisoformat(as_of) if as_of else None,
        types=types, budget_tokens=budget_tokens).to_dict())


@_tool("memory_search")
async def memory_search(query: str, types: list[str] | None = None, handle: str | None = None,
                        ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.search(memory(), query, client=_client(handle, ctx), types=types).to_dict())


@_tool("memory_get")
async def memory_get(id: str, include: list[str] | None = None, handle: str | None = None,
                     ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.get(memory(), id, client=_client(handle, ctx), include=include or ()))


@_tool("memory_why")
async def memory_why(id: str | None = None, handle: str | None = None,
                     ctx: Context | None = None) -> dict[str, Any]:
    def call() -> dict[str, Any]:
        client = _client(handle, ctx)
        if id is None:
            return recall.session_changes(memory(), str(handle))
        return recall.why(memory(), id, client=client)
    return _refusable(call)


@_tool("memory_review")
async def memory_review(kinds: list[str] | None = None, limit: int = 1, handle: str | None = None,
                        ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: recall.review(memory(), client=_client(handle, ctx), kinds=kinds, limit=limit))


@mcp.resource("memory://instructions/{client}", mime_type="application/json",
              description="A client's generated account-level instructions with their revision, as the "
                          "`pv-memory instructions` CLI prints them.")
def instructions(client: str) -> str:
    result = for_vault(None, core_location(), client)
    return json.dumps({"client": client, "rev": result.rev, "text": result.text, "chars": len(result.text),
                       "max_chars": result.max_chars, "fits": result.fits, "pins_included": result.pins_included,
                       "pins_dropped": result.pins_dropped, "pins_lapsed": result.pins_lapsed})


# Write tools (Phase 2): thin calls into core's write path. Writes land in the write-ahead log; the scheduler's
# flusher carries them to the stores. memory_forget stays refused until Phase 3.
def _writer(ctx: Context | None, claimed: str, handle: str | None) -> str:
    """The client a write acts as: the handle's client when there is a handle, else the claimed name."""
    return _client(handle, ctx) if handle else _identify(ctx, claimed)


@_tool("memory_remember")
async def memory_remember(client: str, client_ref: str, claims: list[dict[str, Any]],
                          handle: str | None = None, ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: writes.remember(memory(), client=_writer(ctx, client, handle), client_ref=client_ref,
                                              claims=claims, handle=handle))


@_tool("memory_log_episode")
async def memory_log_episode(handle: str, summary: str, client_ref: str | None = None, topic: str | None = None,
                             quotes: list[Any] | None = None, decisions: list[Any] | None = None,
                             conditions: list[Any] | None = None, corrections: list[Any] | None = None,
                             claim_ids: list[str] | None = None, retention: str | None = None,
                             attachments: list[str] | None = None, ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: writes.log_episode(
        memory(), client=_client(handle, ctx), handle=handle, summary=summary, client_ref=client_ref, topic=topic,
        quotes=[str(q) for q in quotes or ()], decisions=[str(d) for d in decisions or ()],
        conditions=[str(c) for c in conditions or ()], corrections=[str(c) for c in corrections or ()],
        claim_ids=claim_ids or (), retention=retention, attachments=attachments or ()))


@_tool("memory_feedback")
async def memory_feedback(ids: list[str], signal: str, note: str | None = None,
                          handle: str | None = None, ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: writes.feedback(memory(), client=_client(handle, ctx), ids=ids, signal=signal,
                                              note=note))


@_tool("memory_supersede")
async def memory_supersede(old_id: str, value: str | float | bool, user_quote: str, valid_from: str | None = None,
                           reason: str | None = None, handle: str | None = None,
                           ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: writes.supersede(memory(), client=_client(handle, ctx), old_id=old_id, value=value,
                                               user_quote=user_quote, handle=str(handle), valid_from=valid_from,
                                               reason=reason))


@_tool("memory_forget")
async def memory_forget(target: str, mode: str, suppress_for: list[str] | None = None,
                        confirm_token: str | None = None) -> dict[str, Any]:
    return phase_not_enabled("memory_forget", 3).to_dict()


@_tool("memory_checkpoint")
async def memory_checkpoint(handle: str, action: str, task: str | None = None,
                            state: str | None = None, ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: writes.checkpoint(memory(), client=_client(handle, ctx), handle=handle, action=action,
                                                task=task, state=state))


@_tool("memory_verdict")
async def memory_verdict(id: str, rev: str, verdict: str, change: str | None = None,
                         note: str | None = None, handle: str | None = None,
                         ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: verdicts.verdict(memory(), client=_client(handle, ctx), item_id=id, rev=rev,
                                               verdict=verdict, change=change, note=note, handle=handle))


def main() -> None:
    # Open the stores and update the index at startup, so a bad store fails before serving, and name any
    # credential secret a scope needs that is not set.
    identity.report_missing(memory().config("scopes"))
    mcp.run(
        transport="streamable-http",
        host=os.environ.get("PV_MEMORY_HOST", "0.0.0.0"),
        port=int(os.environ.get("PV_MEMORY_PORT", "8080")),
        stateless_http=True,
        json_response=True,
    )


if __name__ == "__main__":
    main()
