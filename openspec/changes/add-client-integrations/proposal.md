# Proposal: add-client-integrations

## Why

The write path, bearer tokens and onboarding are archived, but three of Phase 2's promised pieces still don't work end to end:

- **Inbox:** notes the user writes in `_inbox/`, including the "Memory candidates" blocks that read-only clients produce, are never ingested.
- **Claude Code plugin:** its hooks ship without tests and hard-code the client name.
- **Dashboards:** the four Obsidian dashboards ship with the backend, but nothing installs them.

This is the last Phase 2 slice. The Phase 2 gate, a week of real use, starts once it is archived.

## What Changes

- **Agent-driven inbox ingestion.**
  - The backend reads each note in `_inbox/` as an inbox note: its text, its revision and whether it has been ingested.
  - Each note that has not been ingested is a pending review item of the new kind `inbox`, within the reader's labels.
  - A write-capable agent turns a note into `memory_remember` claims with `source_kind: user_inbox`. Each claim's `user_quote` must be words taken verbatim from a pending note; otherwise the claim is refused. This stops an agent from passing its own inferences off as the user's inbox words.
  - The user's verdict on the item settles the note: `approve` (recorded as shown), `reject` (nothing to keep) or `skip` (later). On `approve` or `reject`, the flusher sets `ingested: true` on the note.
  - Any client can triage the inbox as far as its scope allows, with no client special-cased by name: it sees notes within its read labels, records facts if it may write, and settles notes if it may record verdicts.
  - No model runs on the server, so ADR-003 stays open.
- **The Claude Code plugin finished.**
  - The client name comes from `PV_MEMORY_CLIENT`, with `claude-code` as the default.
  - The plugin's copy of the protocol skill is checked against `skills/`.
  - A marketplace manifest lets the user install the plugin from the repo.
  - Both hooks have tests, including the Stop hook's loop guard and its handling of transcripts it can't parse.
- **Optional dashboard install.**
  - When `PV_MEMORY_OBSIDIAN_DASHBOARDS=install` is set, the flusher installs any of the four shipped Bases dashboards that are missing from `_system/dashboards/`, as one attributed changeset.
  - It never overwrites a dashboard file that already exists.
  - With the setting off, which is the default, nothing changes.
- **Connecting Claude.** A client guide (`docs/clients.md`) covers adding pv-memory to Claude as a custom connector:
  - the server URL;
  - a token sent as an `Authorization: Bearer` header, which Claude custom connectors support on every plan;
  - choosing a client name that the token allows;
  - where to paste the generated instructions.
  - The design's client table is updated to match.
- **Generated instructions.** For a client that may record verdicts, the review step tells the agent how to handle inbox items.
- **Contract.** `inbox` is added to `memory_review`'s `kinds` enum. This is additive within tools v1.
- **Phase 2 outcome.** Every client connects and triages by its scope (ADR-001). This slice's guide and live test use Claude; the `SPEC.md` outcome changes from "ChatGPT and Gemini connected" to "clients connected by scope, live-tested with Claude". Guides for ChatGPT, Gemini and Muse are left for later.

## Placement and decisions

- **Inbox:** ingestion is agent-driven and the server runs no extraction model; ADR-003 stays open (decided 2026-12-11).
- **Clients:** Claude is the client for this slice's guide and live test only (decided 2026-12-11; clarified by the user the same day). Every feature here, inbox triage included, works for any client its scope permits. Claude Code is covered by the plugin.
- **Gemini:** its custom apps require OAuth, and pv-memory does none (ADR-020). Connecting Gemini would need an OAuth-capable gateway in front, which is out of scope here.
- **Inbox files:** files dropped in the inbox are out of scope, since attachments arrive with the Files track. Only text notes are ingested.
- **Contract and schema additions:** `inbox` in `memory_review.kinds` (tools v1, additive) and the `inbox_note` record definition, approved by the user 2026-12-14.

## Capabilities

### New Capabilities
- `inbox`: reading inbox notes, listing pending ones for review, accepting `user_inbox` claims only with a quote from a pending note, marking notes ingested when the user settles them, and letting any client triage as far as its scope allows.
- `claude-code-plugin`: the Claude Code plugin's SessionStart and Stop hooks, its client name, its bundled skill and how it is installed.
- `client-connections`: the client guide for connecting a client to a deployment, starting with Claude.

### Modified Capabilities
- `recall`: inbox notes join the review queue as kind `inbox`, after configuration proposals, and count in `pending_review`.
- `tool-contract`: adds the inbox review kind.
- `storage-port`: inbox notes in canonical reads, `ingested` as the inbox collection's only field pv-memory may set, and a changeset that may install the backend's views.
- `backends/obsidian`: a new dashboard-install requirement; the four dashboards are installed when the deployment opts in, and never overwritten.
- `instructions`: a new inbox step in the review step of clients that may record verdicts and write.

## Impact

- **Code:**
  - `core/recall.py`: review kind `inbox`.
  - `core/verdicts.py`: inbox verdicts.
  - `core/writes.py` and `core/rules.py`: the `inbox_quote_found` check in the closed vocabulary.
  - `core/flush.py`: the `ingested` edits and the dashboard changeset.
  - `core/instructions.py`.
  - `storage/port.py`: the inbox collection, the `MACHINE_OWNED` entry and the `Changeset.views` flag.
  - `storage/backends/obsidian/`: the codec decodes `_inbox/` notes and the backend installs dashboards.
  - `adapters/mcp_server.py`: unchanged apart from the contract.
- **Schemas:**
  - `schemas/tools.v1.json`: the `inbox` kind is added to `memory_review.kinds`, an additive enum value. The contract snapshot is refreshed.
  - `schemas/records.schema.json`: gains an `inbox_note` definition.
- **Plugin:** `plugin/pv-memory-claude-code/` (scripts, manifest), plus a repository-level `.claude-plugin/marketplace.json`.
- **Docs and settings:** `docs/clients.md` (new); the design doc's Client integration section; `SPEC.md` (the change table and the Phase 2 outcome); `.env.example` and `docs/quick-start.md` for `PV_MEMORY_OBSIDIAN_DASHBOARDS`.
- **Dependencies:** none new.
