# SPEC.md — pv-memory build runbook

This runbook turns the design in `docs/design/pv-memory-design.md` into five phases. Each phase is built by one or more OpenSpec changes, needs some decisions first, and closes with a gate. A phase is done when its gate metric is met.

## Change order

Changes are named for what they add, without numbers; this table carries the build order. Only fully specified changes live in `openspec/changes/`. Later phases keep an outline below and get a change when they start.

| # | Change | Phase | Depends on (archived) | Status |
| --- | --- | --- | --- | --- |
| 1 | `add-vault-foundation` | 0 | none | Archived 2026-11-13; Phase 0 gate met |
| 2 | `add-index-and-change-feed` | 1 | 1 | Archived 2026-11-13 |
| 3 | `add-recall-and-authority` | 1 | 2 | Archived 2026-11-17 |
| 4 | `add-read-tools` | 1 | 3 | Archived 2026-11-19; Phase 1 gate met |
| 5 | `add-memory-write-path` | 2 | 4 | Archived 2026-12-08 (Phase 2 slice 1 of 3) |
| 5a | `add-bearer-tokens` | 2 | 5 | Archived 2026-12-11 (Phase 2 slice 2 of 3) |
| 5b | `add-client-integrations` | 2 | 5 | Archived 2026-12-16 (Phase 2 slice 3 of 3) |
| 6 | `add-onboarding` | 2 | 4, 5 | Archived 2026-12-11 |
| 6a | `add-drafted-inbox-notes` | 2 | 5b | Archived 2026-12-16 (#42; released in v0.2.0) |
| 6b | `scope-authorities-by-client` | 2 | 3 | Archived 2026-12-16 (#38, #39; before `add-references`, #43) |
| 6c | `add-references` | 2 | 3 | Archived 2026-12-17 (#43; released in v0.3.0) |
| 6d | `add-entity-aliases` | 2 | 5 | Archived 2026-12-18 (#45; released in v0.4.0; live-tested on v0.6.1) |
| 6e | `refine-agent-guidance` | 2 | 5 | Archived 2026-12-17 (#29, #31, #40, #41, #57; release v0.5.0) |
| 6f | `show-reference-labels` | 2 | 6c | Archived 2026-12-17 (#54; release v0.5.0) |
| 6g | `rebuild-access-journal` | 2 | 5 | Archived 2026-12-17 (#24; release v0.6.0) |
| 7 | `add-forgetting-jobs` (may split) | 3 | 5 | Outline |
| 8 | `add-sleep-cycle` (may split) | 4 | 7 | Outline |

**Archive before depending.** A change whose specs add to a capability starts only after the change that created that capability is archived, so its deltas apply to `openspec/specs/`, not to another change in flight. Archive a change when its tasks pass; archive the last change of a phase only after the user confirms the gate.

## Operating procedure for Claude Code

1. Read `CLAUDE.md`, then the design sections listed for the phase.
2. Open the next change in the order above. Phases 0 and 1 are fully specified. For Phases 2–4, create the change with `/opsx:propose` from the phase outline below, splitting it into slices of about ten tasks or fewer, and get the user's approval on each proposal before writing code.
3. Implement with `/opsx:apply`, one task at a time. Each scenario's named test must exist and pass before its task is checked off.
4. Archive each change with `/opsx:archive` when its tasks pass and before starting a change that depends on it.
5. After the phase's last change, run `/gate-check <phase>`. If the gate needs a real-world measurement (device sync, a week of use), say so and stop. Archive that last change only after the user confirms the gate.

Stop and ask when a task needs a decision listed in `docs/decisions/README.md`, real credentials, or a change to a frozen schema.

## Phase 0 — Vault foundation

- **Change:** `add-vault-foundation`
- **Capabilities:** `storage-port`, `records`, `backends/obsidian`
- **Design sections:** Storage backends; Record model; Obsidian backend; Sync and conflict model
- **Outcome:** the read half of the storage port with obsidian as its only backend, in files, git and encrypted sync modes; three vaults seeded from `vault-templates/`; a `vault-check` validator; the backend's optional Bases dashboards; a watcher that checks each vault every 2 minutes; and an edit on a mobile device reaching the server.
- **Decisions first:** ADR-005 (Obsidian sync modes; accepted)
- **Gate:** an edit made on a mobile device is visible in the server clone within 15 minutes, three times out of three.

## Phase 1 — Read path

- **Changes:** `add-index-and-change-feed`, `add-recall-and-authority`, `add-read-tools`
- **Capabilities:** `index`, `core-architecture`, `recall`, `authority`, `tool-contract`, `instructions`; adds to `storage-port`
- **Design sections:** pv-memory MCP server; Read path; Authority registry; Typed memory model
- **Outcome:** pv-memory-core (types, rules engine, activation, supersession resolver), the SQLite index (FTS5 and sqlite-vec), read tools (`memory_context`, `memory_recall`, `memory_get`, `memory_why`, `memory_review`), the full tools v1 contract, authority hints, generated client instructions (`pv-memory instructions` and the `memory://instructions/{client}` resource), a Docker image any host can run, and Claude connected. Deployment itself is the deployer's step.
- **Decisions first:** ADR-004 (embedding model)
- **Gate:** on the seeded probe set, abstention recall ≥ 80%, authority compliance ≥ 95% and stale-answer rate < 5%.

## Phase 2 — Writes

- **Changes (split decided 2026-11-19):**
  1. `add-memory-write-path` (archived 2026-12-08; see `openspec/changes/archive/2026-12-08-add-memory-write-path/`): the write path, per-client credentials and write scopes.
  2. `add-bearer-tokens` (archived 2026-12-11; see `openspec/changes/archive/2026-12-11-add-bearer-tokens/`): every call authenticated with a bearer token whose allow list bounds the client names it may claim (ADR-020). Renamed from `add-client-scopes` on 2026-12-08, when task scopes and OAuth in pv-memory were dropped.
  3. `add-client-integrations` (archived 2026-12-16; see `openspec/changes/archive/2026-12-16-add-client-integrations/`): `_inbox/` triage by any client its scope permits, the Claude Code plugin, the client guide (`docs/clients.md`, Claude first) and the optional dashboard install.

  `add-onboarding` came between slices 2 and 3 (archived 2026-12-11; see `openspec/changes/archive/2026-12-11-add-onboarding/`).
- **Expected capabilities:** `write-path`, `scopes`, `conflicts`; adds to `storage-port`, `backends/obsidian`, `tool-contract`
- **Design sections:** Write path; Security, privacy and purge (scopes); Client integration
- **Outline:**
  - Write-ahead log with read-your-writes; the flusher applies one changeset per store through the port when the oldest pending operation reaches `committer.interval_minutes` or pending operations reach `committer.max_ops` (policies; 5 and 20 by default) and appends it to the ledger in mem-system; in obsidian git and encrypted modes each changeset is a commit with trailers (Op-Ids, Refs, On-Behalf-Of, Client, Scope), refused without Refs; `_system/activity/<date>.md`
  - The system store module, outside the storage port because mem-system is a local Git repo whatever the backend: creates the repo if it is missing, appends JSONL, commits with trailers, and pushes to an optional backup remote. It has one writer: other processes queue entries in SQLite, and the flusher in the scheduler container drains the queue with each flush
  - In obsidian encrypted mode, push trees in the Fit plugin's encrypted format (paths and contents), and name the files pv-memory creates by record id alone
  - The port's write half: `apply(changeset)` against base revisions, a stale base reported as a conflict; the flusher writes and moves on for `writes: conditional` backends, and checks, writes and verifies for `check_then_write` backends; the obsidian codec gains encoding, and a round-trip test joins the conformance suite
  - Tools: `memory_remember`, `memory_log_episode`, `memory_feedback`, `memory_supersede`, `memory_checkpoint`, `memory_verdict`
  - `memory_verdict` approves skills and pins: it writes `status`, `approved_at` and `approved_rev` (from `approvals.approvable_text`) for the revision the user saw. Until then nothing can re-approve, so recall withholds lapsed skills and returns lapsed pins flagged `approval: lapsed`, and `vault-check` warns about both (decided 2026-11-17). Revisit whether lapsed pins should be withheld like skills once re-approval exists
  - Client scopes from the scopes config; a client self-identifies, and each call's bearer token must allow that client (ADR-020, `add-bearer-tokens`). Task scopes were dropped on 2026-12-08
  - Routing: semantic, pinned request, procedural proposal, quarantine, override with ratification
  - Secret scrubber at write time; instruction-pattern detector; canonicalizer hook
  - Conflict queue: three-way, field-by-field comparison in core; overlapping field edits wait for the user via `memory_review`
  - Residency check: a record whose sensitivity label the backend may not hold is refused and stays in the log and the review queue. Waits for ADR-011's per-backend label lists; not in `add-memory-write-path`, and until then no write is refused for residency
  - `attachments` on `memory_remember` and `memory_log_episode` accept ids of existing attachment records only; bytes arrive with the Files track
  - Optional dashboard install by the flusher, only when the obsidian backend config opts in (`add-client-integrations`)
  - `_inbox/` ingestion as first-party claims; the Claude Code plugin with SessionStart and Stop hooks; further clients connected, each read-only or read-write by its scope (ADR-001) (`add-client-integrations`)
- **Outcome:** write-ahead log, flusher (the committer in obsidian git and encrypted modes) with trailers, the changeset ledger and the activity file, write tools, client scopes, quarantine routing, secret scrubber, canonicalizer hook, conflict queue, `_inbox/` ingestion, the Claude Code plugin, and clients connected by scope, live-tested with Claude.
- **Decisions first:** ADR-001, ADR-002 and ADR-006, all accepted 2026-11-19. ADR-019 (canonicalizer model) is decided by measurement inside `add-memory-write-path`.
- **Gate:** one week of real use with zero unresolved conflicts and quote discipline ≥ 90%, measured after the last Phase 2 slice.

## Phase 3 — Forgetting

- **Change:** `add-forgetting-jobs` (outline; propose when Phase 2 is archived)
- **Expected capabilities:** `forgetting`, `retention`; adds to `storage-port` (forget and purge), `recall` (suppression), `tool-contract` (`memory_forget` enabled)
- **Design sections:** Jobs; Typed memory model; Security, privacy and purge
- **Outline:**
  - Activation refresh hourly and nightly; tier changes flushed as one changeset a night
  - Supersession reconciler sweep; quarantine sweeper (14 days); episode retention by class with lineage protection
  - Working-memory and scope expiry
  - `memory_forget` with suppress, forget and hard purge; two-step confirm token
  - Purge executor through the port's `forget(ids)` and `purge(ids)`, at the strongest level the backend's `purge` capability claims: lineage cascade, index and vector removal, blob deletion, tombstones in mem-system (ids and hashes only), backups beyond use
  - Conformance suite: forget and purge leave nothing in the backend, blob store, index or vectors
  - Reference validator against each master named in the authority registry, with read-only credentials
  - Weekly health report in `_system/reports/`, including records skipped or left out of the index
- **Outcome:** activation refresh (Petrov hybrid ACT-R), tier commits, supersession reconciler, quarantine sweeper, episode retention, working-memory and scope expiry, two-step forget, purge executor with lineage and tombstones, reference validator, weekly health report.
- **Decisions first:** ADR-007 (hard-purge cadence, sensitive vault)
- **Gate:** zero leftovers in the deletion-completeness check and a stale-answer rate under 5%.

## Phase 4 — Dreams

- **Change:** `add-sleep-cycle` (outline; propose when Phase 3 is archived)
- **Expected capabilities:** `consolidation`, `eval-gate`; adds to `storage-port` (proposal sets)
- **Design sections:** Jobs (sleep cycle and eval gate); Evaluation and operations
- **Outline:**
  - Consolidator per ADR-003, limited to allowed actions: merge duplicates, propose supersessions and claims from quoted episodes, regenerate hub blocks, draft procedural proposals
  - Proposal set `dream/YYYY-MM-DD` through the port's `proposals` capability: a branch and pull request in obsidian git mode, staged in mem-system and shown in `memory_review` elsewhere; the live store is never modified directly
  - Eval gate scoring two index builds (main, and main plus the proposal set) on six probe families: current-value, historical, abstention, domain leakage, poisoning canaries, authority routing
  - Monthly calibration of d, τ and range weights as a proposal set against the policies config
  - Muse connected with a quarantine-only scope
- **Outcome:** consolidator, proposal sets (a dream branch and pull request on Git backends), eval gate with six probe families, monthly calibration, Muse connected at quarantine scope.
- **Decisions first:** ADR-003 (consolidation model)
- **Gate:** four consecutive dreams non-inferior to main in every probe family.

## Optional track — Additional storage backends

Propose `add-storage-backend-<name>` after Phase 2 and once ADR-010 picks a backend (with ADR-011 and ADR-012). It covers the full storage port, the conformance suite and the backend itself. Gate: the conformance suite passes and backend parity holds on the probe set.

## Optional track — Files

Propose `add-file-attachments` after Phase 3. Ship the blob store, attachment records, inbox files and extraction first. Add protocol uploads and downloads through the MCP file-uploads extension only after ADR-013 and ADR-014 are decided and the extension has a stable revision. Gate: canary files are never promoted out of quarantine, and deletion completeness holds for blobs.

## Optional track — Transcript archive

Propose `add-transcript-archive` only after ADR-009 is accepted. It covers the OTel collector pipeline in `deploy/otel-collector.yaml`, the sealer, export import, backfill miner, capture-recall report and archive expiry, with the 60-day decision rule from the design's Evidence retention section.

- **Spike first (ADR-015):** before proposing the change, run MemPalace in a throwaway sidecar on a synthetic export set, with no network and no access to the vaults. Measure search recall on user turns, check that a month can be expired completely, and record the result for ADR-015. Do not add MemPalace to `pyproject.toml`.

## Definition of done for any task

- The scenario's named test exists and passes.
- `uv run ruff check .` is clean and `uv run mypy src` passes for touched modules.
- No invariant in `CLAUDE.md` is weakened.
- Borrowed ideas are credited in `docs/lineage.md`.
