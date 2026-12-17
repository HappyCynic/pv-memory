# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""MCP front end. Thin: tools delegate to core and return core results.

Uses the MCP Python SDK v2 (`MCPServer`, formerly FastMCP in v1). Streamable HTTP with
stateless JSON responses. Write tools call core's write path (Phase 2); memory_forget is refused until Phase 3.
Tool names, titles, descriptions, annotations and input schemas come from the contract in
schemas/tools.v1.json, so clients see exactly the frozen schema; each tool's parameters match it,
which the contract tests check.
Every HTTP request except GET /healthz must carry a bearer token from the server config file (ADR-020); the
middleware answers 401 otherwise, before any MCP handler runs. A client names itself, and core checks that the
call's token allows that name (core/identity.py). Scoped reads take the handle memory_context returns, which names
the client it was minted for.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import sys
from collections.abc import Callable
from datetime import date
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from pv_memory.core import access, configuration, identity, onboarding, recall, verdicts, writes
from pv_memory.core.contract import load_contract
from pv_memory.core.instructions import for_memory
from pv_memory.core.recall import Memory, Refused
from pv_memory.core.rules import Refusal, phase_not_enabled
from pv_memory.core.sync import serving

CONTRACT = load_contract("v1")
_TOOLS = {t["name"]: t for t in CONTRACT["tools"]}
mcp = MCPServer("pv_memory_mcp", instructions=CONTRACT["instructions"], version=CONTRACT["version"])
_memory: Memory | None = None
_tokens: access.TokenTable | None = None
HEALTH_PATH = "/healthz"
log = logging.getLogger("pv_memory.server")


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


def bearer_of(headers: Any) -> str | None:
    """The bearer value of an Authorization header, or None."""
    if not headers:
        return None
    value = next((v for k, v in headers.items() if k.lower() == "authorization"), "")
    scheme, _, token = str(value).partition(" ")
    return (token.strip() or None) if scheme.lower() == "bearer" else None


def _allowed(ctx: Context | None) -> frozenset[str] | None:
    """The client names the call's token allows, or None when no configured token reached this call."""
    found = _tokens.resolve(bearer_of(_headers(ctx))) if _tokens is not None else None
    return found.clients if found is not None else None


def _identify(ctx: Context | None, claimed: str) -> str:
    """The client this call acts as: the claimed name, when the call's token allows it (core decides)."""
    return identity.resolve(claimed=claimed, allowed=_allowed(ctx))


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
async def instructions(client: str) -> str:  # async: runs on the loop's thread, which owns the index connection
    result = for_memory(memory(), client)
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


@_tool("memory_draft_note")
async def memory_draft_note(client: str, client_ref: str, body: str, source_kind: str, about: str | None = None,
                            sensitivity: str | None = None, handle: str | None = None,
                            references: list[dict[str, Any]] | None = None,
                            ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: writes.draft_note(memory(), client=_writer(ctx, client, handle), client_ref=client_ref,
                                                body=body, source_kind=source_kind, about=about,
                                                sensitivity=sensitivity, handle=handle, references=references or ()))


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
                           reason: str | None = None, handle: str | None = None, statement: str | None = None,
                           ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: writes.supersede(memory(), client=_client(handle, ctx), old_id=old_id, value=value,
                                               user_quote=user_quote, handle=str(handle), valid_from=valid_from,
                                               reason=reason, statement=statement))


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


@_tool("memory_config")
async def memory_config(handle: str, ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: configuration.describe(memory(), _client(handle, ctx)))


@_tool("memory_configure")
async def memory_configure(handle: str, change: list[dict[str, Any]], user_quote: str,
                           ctx: Context | None = None) -> dict[str, Any]:
    return _refusable(lambda: configuration.propose(memory(), client=_client(handle, ctx), handle=handle,
                                                    change=change, user_quote=user_quote))


@mcp.prompt(name="onboarding", title="Set up memory",
            description="A guided conversation that asks how you want to use memory and turns each answer into a "
                        "configuration proposal you approve. Pass this client's name, as in memory_context.")
async def onboarding_prompt(client: str, ctx: Context | None = None) -> str:
    try:
        return onboarding.prompt(memory(), _identify(ctx, client))
    except Refused as e:
        return f"{e.refusal.message} {e.refusal.instruction}"


@mcp.custom_route(HEALTH_PATH, methods=["GET"], include_in_schema=False)
async def healthz(request: Request) -> Response:
    """Open to container health checks; says nothing about tokens, clients or memory."""
    return JSONResponse({"status": "ok"})


class BearerAuth:
    """Refuses every HTTP request but GET /healthz unless it carries a configured bearer token (ADR-020)."""

    def __init__(self, app: ASGIApp, tokens: access.TokenTable):
        self.app, self.tokens = app, tokens

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or (scope.get("path") == HEALTH_PATH and scope.get("method") == "GET"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope.get("headers") or []}
        if self.tokens.resolve(bearer_of(headers)) is None:
            body = json.dumps({"error": "unauthorized"}).encode()
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(body)).encode()),
                                    (b"www-authenticate", b'Bearer realm="pv-memory"')]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


def app(tokens: access.TokenTable, host: str = "127.0.0.1") -> ASGIApp:
    """The served app: Streamable HTTP with stateless JSON responses, behind the bearer middleware."""
    global _tokens
    _tokens = tokens
    inner = mcp.streamable_http_app(stateless_http=True, json_response=True, host=host)
    return BearerAuth(inner, tokens)


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    try:  # the token file first: without it nothing may be served
        tokens = access.load()
    except access.ConfigError as e:
        sys.exit(f"pv-memory: {e}")
    # Open the stores and update the index at startup, so a bad store fails before serving.
    for label, client in tokens.unknown_clients(memory().config("scopes")):
        log.warning("token %s allows %s, which the scopes config does not define; calls claiming it are refused",
                    label, client)
    host = os.environ.get("PV_MEMORY_HOST", "0.0.0.0")
    uvicorn.run(app(tokens, host), host=host, port=int(os.environ.get("PV_MEMORY_PORT", "8080")))


if __name__ == "__main__":
    main()
