# Proposal: add-memory-write-path

## Why

Phase 1 can read memory but nothing can add to it: every write tool returns `phase_not_enabled`, so the user's facts still live in each client's own memory. Phase 2 makes pv-memory the system of record, and this change is its first slice: the write path every later write builds on, with writes tied to the client that made them.

## What Changes

- **Write tools enabled:** `memory_remember`, `memory_supersede`, `memory_log_episode`, `memory_feedback`, `memory_checkpoint` and `memory_verdict` become thin calls into core, within the frozen tools v1 contract. `memory_forget` keeps refusing until Phase 3.
- **The write gate:** every write passes one gate in `core/rules.py`: schema, secret scrubber, domain guard, scope, quote and source, and a deterministic instruction-pattern detector (four families, normalized text, bounded patterns). The gate routes each item as the design's routing table says: semantic, pin request, skill proposal, quarantine, rejected, or held for the user's ratification.
- **Canonicalizer hook:** maps subjects to entities and predicates to the vocabulary, turns duplicates into corroborations and same-key claims into supersessions. A deterministic default ships. An optional local model can sit behind the hook as an extra, and ADR-019 picks it by measurement (decided 2026-11-19).
- **Write-ahead log with read-your-writes:** a write lands in the log and the index in one SQLite transaction and returns a receipt with status `pending_commit`; every client sees it on its next call.
- **Flusher:** in the scheduler container, the only process that writes stores. Every 5 minutes or 20 operations it applies one changeset per store through the port, appends it to the changeset ledger in mem-system, adds the day's activity file, and in obsidian git and encrypted modes commits with the trailers (Op-Ids, Refs, On-Behalf-Of, Client, Scope). A changeset without Refs is refused.
- **System store module:** mem-system as a local Git repo whatever the backend: created when missing, JSONL appends, commits with trailers, optional push to a backup remote.
- **The port's write half:** `apply(changeset)` against base revisions, with a stale base reported as a conflict; the obsidian codec gains encoding, with a round-trip test; encrypted mode pushes Fit-encrypted trees and names the files pv-memory creates by record id alone.
- **Conflict queue:** core compares base, pending and current values field by field at flush time. Edits to different fields merge; an operation that touches a field the user also changed waits in the log, and `memory_review` asks the user to settle it.
- **Verdicts:** `memory_verdict` approves, changes, skips or ratifies quarantine items, pin requests, skill proposals, held inferences and conflicts, and is refused with `stale_revision` when the item changed since it was shown. Approving a pin or skill writes `approved_at` and `approved_rev` for the content the user saw.
- **Client identity (ADR-006, decided 2026-11-19):** a client self-identifies by name. A scope may name a credential; then a call claiming that client must present it, and a call presenting it acts as that client. The server enforces every scope; no deployment is split for isolation.
- **Decisions recorded 2026-11-19:** ADR-001 (no client or plan is special-cased; write access is configuration), ADR-002 (built-in memory is the user's choice per client, set through onboarding), ADR-006 (above). ADR-019 (canonicalizer model) is opened, to be decided from this change's measurement.

## Placement and scope

This is the first of three Phase 2 slices (decided 2026-11-19):

1. `add-memory-write-path` (this change): the write path, per-client credentials and scopes for writes.
2. `add-client-scopes`: task scopes with expiry (8 hours by default, 72 at most) and OAuth 2.1 bearer validation (`PV_MEMORY_TOKEN_ISSUER`, `PV_MEMORY_TOKEN_AUDIENCE`).
3. `add-client-integrations`: `_inbox/` ingestion, the Claude Code plugin hooks, connecting further clients, and the optional dashboard install.

`add-onboarding` follows the write path, as planned.

Out of scope here:
- The residency check. It needs the per-backend label lists that ADR-011 decides, so it waits for that decision; until then no write is refused for residency.
- Hard purge and forgetting, which are Phase 3.
- File bytes and uploads, which belong to the Files track. `attachments` accepts only ids of existing attachment records.

## Capabilities

### New Capabilities

- `write-path`: the write gate and routing, canonicalization, the write-ahead log and read-your-writes, the write tools' behavior, the flusher, the changeset ledger, trailers and the activity file
- `scopes`: client identity (self-identified or by credential) and what each client's scope lets it write and approve
- `conflicts`: three-way field comparison at flush time and the conflict review items that settle overlapping edits

### Modified Capabilities

- `storage-port`: adds the write half, `apply(changeset)` against base revisions
- `backends/obsidian`: adds encoding with a round trip, commits in git and encrypted modes, and Fit-encrypted pushes with id-only file names
- `core-architecture`: the phase refusal scenario covers `memory_forget` once writes are enabled, a write refusal names the scope, and only the flusher writes stores
- `recall`: the review queue lists pin requests, held inferences and conflicts beside quarantine items and skill proposals

## Impact

- **Code:**
  - `core/`: write gate, routing, canonicalizer hook, verdicts, conflicts, identity.
  - `storage/`: `wal.py`, `system.py`, the port's write half, obsidian encoding and commits.
  - `jobs/`: flusher and scheduler.
  - `adapters/mcp_server.py`: write tools and credential checks.
- **Schemas:** `records.schema.json` gains a pin-request record, `config.schema.json` makes `credential_ref` optional, and `tools.v1.json` is unchanged.
- **Templates:** pin-request and activity folders; the `chatgpt` scope loses its plan comment.
- **Dependencies:** the git CLI in the image (already used by the watcher). The canonicalizer model is an optional extra whose package depends on ADR-019 and is added only with your approval. Nothing sends vault content off the host.
- **Docs:** the design doc's write path, client integration and security sections; `.env.example` for credentials and `PV_MEMORY_ON_BEHALF_OF`.
- **Depends on:** `add-read-tools`, archived 2026-11-19.
