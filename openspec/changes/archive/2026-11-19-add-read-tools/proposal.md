# Change: add-read-tools (Phase 1, slice 3 of 3)

## Why

Clients reach memory only through the MCP tool surface, and the contract freezes when Phase 1 ships, so the surface, its refusals and its instructions must be complete and stable before writes exist. Design sections: pv-memory MCP server; Client integration (generated instructions).

## What Changes

- Read tools `memory_context`, `memory_recall`, `memory_search`, `memory_get`, `memory_why`, `memory_review` as thin calls into core; write tools return an agent-readable refusal until Phase 2
- `memory_search`, the exhaustive search adopted in ADR-017: every current match, no budget, a description that warns it can be slow
- Recall results as decided in `add-recall-and-authority`: an optional `overflow_hint` when items are left out, `abstained` only when nothing clears the answer threshold, and `approval: "lapsed"` on pins edited since approval, each explained in the tool descriptions
- Core `get` and `review` functions for `memory_get` and `memory_review` (added 2026-11-17): a record through the read gate with its evidence, history and lineage; the pending quarantine items and skill proposals with their revisions and allowed verdicts
- Scoped read tools require a handle from `memory_context`, which tells a Phase 1 server the client's read scope; `memory_get` and `memory_review` gain an optional `handle`, and so do `memory_feedback` and `memory_verdict`, so a later phase can tie them to a session without a breaking change
- Server settings: `PV_MEMORY_CORE_STORE` and `PV_MEMORY_EPISODES_STORE`, with the shared index and journal in `PV_MEMORY_DATA_DIR`
- `memory_get` returns attachment metadata, never bytes, upload targets or URLs
- The complete tools v1 contract in `schemas/tools.v1.json`, frozen at the end of this slice
- Server instructions from the contract, and generated client instructions served by the `memory://instructions/{client}` resource as well as the CLI
- A Docker image any host can run, and Claude connected (the deployment lives in the deployer's own repo)
- The Phase 1 gate measurement

## Capabilities

### New Capabilities

- `tool-contract`: the frozen v1 surface, additive-only evolution, server instructions, a backend-neutral surface and attachment metadata only
- `instructions`: each client's account-level instructions, generated from its scope, the authority registry and pinned memory

### Modified Capabilities

- `core-architecture`: adds agent-readable refusals and the server configuration
- `recall`: adds record get and the review queue

## Dependencies

- `add-recall-and-authority` archived first
- Freezing the contract is an "ask before" step in CLAUDE.md: confirm with the user before task 7
- The `memory_search` tool and the optional result fields were approved by the user with ADR-017 and the recall decisions of 2026-11-17; they enter the contract before it freezes

## Impact

- Code: `adapters/mcp_server.py`, `core/recall.py`, `core/instructions.py`, `.env.example`, `schemas/tools.v1.json`, `tests/snapshots/`, `deploy/*`
- Docs: the design doc's tool table and its tool count (twelve becomes thirteen)

## Gate

The Phase 1 gate in SPEC.md: on the seeded probe set, abstention recall ≥ 80%, authority compliance ≥ 95%, stale-answer rate < 5%.
