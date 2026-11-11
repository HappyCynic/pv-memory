"""MCP front end (Phase 1). Thin: tools delegate to core and return core results.

Uses the MCP Python SDK v2 (`MCPServer`, formerly FastMCP in v1). Streamable HTTP with
stateless JSON responses. Write tools return an agent-readable refusal until Phase 2.
Tool names, descriptions and annotations come from the frozen contract in schemas/tools.v1.json.
"""
from __future__ import annotations

import os
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from pv_memory.core.contract import load_contract
from pv_memory.core.rules import phase_not_enabled

CONTRACT = load_contract("v1")
_TOOLS = {t["name"]: t for t in CONTRACT["tools"]}
mcp = MCPServer("pv_memory_mcp", instructions=CONTRACT["instructions"], version=CONTRACT["version"])


def _ann(name: str) -> ToolAnnotations:
    a = _TOOLS[name]["annotations"]
    return ToolAnnotations(
        title=_TOOLS[name]["title"],
        read_only_hint=a["readOnlyHint"],
        destructive_hint=a["destructiveHint"],
        idempotent_hint=a["idempotentHint"],
        open_world_hint=a["openWorldHint"],
    )


def _desc(name: str) -> str:
    return str(_TOOLS[name]["description"])


@mcp.tool(name="memory_context", description=_desc("memory_context"), annotations=_ann("memory_context"))
async def memory_context(client: str, topic: str | None = None) -> dict[str, Any]:
    raise NotImplementedError("Phase 1: openspec/changes/add-read-tools")


@mcp.tool(name="memory_recall", description=_desc("memory_recall"), annotations=_ann("memory_recall"))
async def memory_recall(
    query: str,
    mode: str = "current",
    as_of: str | None = None,
    types: list[str] | None = None,
    budget_tokens: int | None = None,
    handle: str | None = None,
) -> dict[str, Any]:
    raise NotImplementedError("Phase 1: openspec/changes/add-read-tools")


@mcp.tool(name="memory_remember", description=_desc("memory_remember"), annotations=_ann("memory_remember"))
async def memory_remember(
    client: str, client_ref: str, claims: list[dict[str, Any]], handle: str | None = None
) -> dict[str, Any]:
    return phase_not_enabled("memory_remember", 2).to_dict()


# Remaining v1 tools (memory_get, memory_why, memory_review in Phase 1; memory_log_episode,
# memory_feedback, memory_supersede, memory_forget, memory_checkpoint, memory_verdict in
# Phase 2 or 3) follow the same pattern. The contract test checks all twelve are registered
# once Phase 1 completes.


def main() -> None:
    mcp.run(
        transport="streamable-http",
        host=os.environ.get("PV_MEMORY_HOST", "0.0.0.0"),
        port=int(os.environ.get("PV_MEMORY_PORT", "8080")),
        stateless_http=True,
        json_response=True,
    )


if __name__ == "__main__":
    main()
