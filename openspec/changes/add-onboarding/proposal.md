# Proposal: add-onboarding

## Why

Configuring pv-memory today means hand-editing three YAML blocks in `_system/` (scopes, authorities, policies) and knowing the design well enough to get them right, and the six sensitivity labels are fixed in code even though which labels exist and who reads them is a deployment's business. The user should get the server running from short deployment docs, then configure everything else by telling an agent how they want to use their memory, with every change approved by the user before it applies.

## What Changes

- Deployment documentation is cut to the basics of getting the server running: the image, the compose files, the `.env` settings, mounting or syncing the stores, and connecting a first client. Everything after that points to the onboarding conversation.
- An onboarding conversation, held with any client whose scope may record verdicts, asks how the user wants to use memory (which clients, which kinds of information, who may read what, which servers own which domains) and turns the answers into configuration proposals.
- New read-only tool to read the deployment's current configuration, and a new write tool to propose a configuration change; both are additive to tools v1. A proposal is a pending review item: `memory_review` lists it with its revision and `memory_verdict` applies it for the revision the user saw. No agent applies configuration on its own, and approval is never inferred from conversation.
- The sensitivity label list becomes deployment configuration. The built-in six labels become the template's starting list, not a closed vocabulary in `core/types.py`, `schemas/records.schema.json` or `schemas/config.schema.json`. The tools v1 contract already accepts any label name (commit 070bd8d).
- Removing a label that records still carry is refused; the agent offers to relabel those records first, and each relabel is its own reviewed change.
- A record carrying a label the deployment does not define is readable by no client, and `vault-check` reports it.
- Each client's built-in memory policy becomes a scope setting (ADR-002, accepted 2026-11-19). Onboarding asks which clients to configure, what restrictions each has (read-only, quarantine, the types it may write, the labels it may read, verdicts), and what each keeps in its own built-in memory; the generated instructions carry the answer instead of the fixed "Keep personal facts out of built-in memory." line.
- Configuration changes take effect without restarting the server; today scopes are read once at startup.
- **BREAKING (config schema only):** `read_labels` and record `sensitivity` validate against the deployment's label list instead of a fixed enum. Existing stores keep working, because the template's list is the current six labels.

## Placement and decisions

- Phase 2, after `add-memory-write-path` and `add-bearer-tokens`: proposals need the write path and authenticated calls, so a client cannot grant itself labels (decided 2026-11-19; re-based on the specs 2026-12-11). Every call carries a bearer token whose allow list bounds the client names it may claim (ADR-020); tokens live in the server config file, which no proposal can change.
- Clients whose scope has `verdicts: true` may propose configuration changes; others are refused (decided 2026-11-19).
- Configuration travels over new tools rather than fields on existing ones (decided 2026-11-19).
- The label list lives in `_system/scopes.md`, as a `labels:` block beside the clients (decided 2026-12-11).

## Capabilities

### New Capabilities
- `configuration`: reading the deployment's configuration over MCP, proposing changes, approving them through the review queue, validating and applying them, and reloading them without a restart.
- `onboarding`: the guided conversation that asks the user how they want to use memory and produces configuration proposals, and the deployment documentation that gets a server to the point where that conversation can start.

### Modified Capabilities
- `records`: sensitivity labels validate against the deployment's label list; `vault-check` reports records whose label is undefined.
- `recall`: a record whose label the deployment does not define is never returned, instead of reading as personal.
- `instructions`: the built-in memory step follows the client's `built_in_memory` setting instead of fixed text.
- `tool-contract`: two new tools. This capability is created by `add-read-tools`; its delta applies after that change is archived.

## Impact

- Code: `core/types.py` (`Sensitivity` enum and `DEFAULT_SENSITIVITY`), `core/records.py` (`sensitivity_of`), `core/recall.py` (config loaded per request instead of at startup), `core/rules.py` (new checks for configuration proposals), `core/instructions.py` (pins with undefined labels, the built-in memory step), a new core module for configuration proposals, `adapters/mcp_server.py` (two tools, an onboarding prompt), `storage` (writing `_system/` configs through the port's write half).
- Schemas: `schemas/config.schema.json` (label list, `read_labels`), `schemas/records.schema.json` (`sensitivity`), `schemas/tools.v1.json` (two new tools).
- Docs: `README.md`, `docs/setup-obsidian.md`, a new deployment quick start, and the design doc's Client integration and Security sections.
- Depends on: `add-read-tools` (archived) and `add-memory-write-path` (archived).
