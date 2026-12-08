# Design: add-memory-write-path

## Context

See proposal.md for why. The state this design starts from:

- Phase 1 is archived (2026-11-19). The tools v1 contract is frozen and already defines all six write tools; each returns `phase_not_enabled` from `adapters/mcp_server.py`. This change only fills them in.
- `core/rules.py` holds one rules engine with a closed `Check` vocabulary. The write-side checks (`scope_allows`, `no_secret`, `not_mastered`, `has_user_quote`, `first_party_source`, `no_instruction_pattern`) are already named. Only the read gate is wired today.
- `core/scrubber.py` detects secrets without echoing them; `core/authority.py` classifies mastered domains; `core/approvals.py` computes `content_rev` over `approvable_text`.
- The index (`storage/index.py`) is a cache rebuilt from the stores. The journal (`storage/journal.py`, `journal.sqlite` in `PV_MEMORY_DATA_DIR`) is not a cache; it holds access events and handles.
- `storage/wal.py`, `storage/committer.py` and `jobs/scheduler.py` are placeholders. `storage/system.py` only reads the probe set.
- The obsidian backend decodes only. `fit.py` already has `encrypt_content` and `encrypt_path`. The template already has `00-pinned/_requests/`, `20-procedural/_proposals/` and `_system/activity/`.
- The template's scopes give every client a `credential_ref`. Nothing reads it yet.

## Goals / Non-Goals

**Goals:**
- One write path for every client and tool, through one gate, with each write visible on the next call and attributed in the ledger.
- Stores written by one process only, the flusher, so concurrency stays inside SQLite and Git.
- Identity as ADR-006 sets it: self-identified by default, credential-bound when the deployment configures it.

**Non-Goals:**
- Task scopes, their expiry and OAuth 2.1 bearer validation: `add-client-scopes`.
- `_inbox/` ingestion, the Claude Code plugin, connecting further clients and the dashboard install: `add-client-integrations`.
- The residency check, which waits for ADR-011.
- Forgetting and purge (Phase 3) and file bytes (the Files track).

## Decisions

### 1. Identity is resolved in core from what the adapter passes (ADR-006, decided 2026-11-19)
The adapter reads the bearer credential from the HTTP `Authorization` header and passes it, with the claimed client name or the handle, to a core identity function. Core resolves the client:
- If the credential matches a scope's secret, that scope's client is used, whatever name the call claims.
- If a credential matches no scope's secret, the call is refused with `unknown_credential`.
- If the claimed client's scope names a credential and none was presented, the call is refused with `credential_required`.
- Otherwise the claimed name is used.

Comparison is constant-time. Each secret is read from the server environment variable that `credential_ref` names, or from the file that `<credential_ref>_FILE` names, which suits Docker secrets. The value never reaches a log, the journal or the ledger.

Handles record their client at minting, so a handle carries identity across calls but never replaces a required credential.

The two identity refusals join the closed vocabulary as checks, so identity goes through the rules engine like every other gate.

*Alternative considered:* requiring a credential for every client. Not chosen, by ADR-006.

### 2. The write-ahead log is its own SQLite file; the index is an overlay
`wal.sqlite` in `PV_MEMORY_DATA_DIR` holds one row per operation:
- the op id (`wal-<ULID>`) and kind;
- the target store and the canonical record or field edits;
- the base revision and base record;
- the client, the scope and the Refs (the handle, or the `client_ref` when there is none);
- the status: `pending`, `held`, `committed` or `refused`.

A tool call commits its WAL rows first, then writes the same records into the index marked `pending_commit`. Recall reads them like any other record, through the same read gate.

On startup and after any index rebuild, pending and held operations are re-applied to the index. The index stays a cache, and a crash between the two writes loses nothing.

`client_ref` is unique per client, which makes `memory_remember` idempotent.

*Alternative considered:* the WAL inside the index file. Rejected, because rebuilding the index would drop pending writes. ATTACH-based cross-file transactions are not atomic under SQLite's WAL journal mode either.

### 3. One write gate, then routing
The write gate is a `Gate` in `core/rules.py` with these checks, in order:
1. the contract schema;
2. `no_secret`;
3. `not_mastered`;
4. `scope_allows`;
5. `has_user_quote` and `first_party_source`, with `has_user_quote` overridable by an override reason;
6. `no_instruction_pattern`;
7. `attachments_exist`.

Routing in a new `core/routing.py` reads the decision and picks the destination from the design's routing table. It adds no ad hoc checks of its own:
- Every block is a refusal naming its check.
- `no_instruction_pattern` and `first_party_source` failures route to quarantine instead of refusing.
- An override routes to "held for ratification".

New checks join the closed vocabulary:
- `credential_required`
- `unknown_credential`
- `attachments_exist`
- `stale_revision`, used by verdicts and by onboarding later
- `refs_missing`, used by the flusher

Check names double as refusal rule names, as today.

### 4. Deterministic instruction-pattern detector
`core/patterns.py` holds the four families as bounded regular expressions over normalized text: NFKC, zero-width and bidirectional controls removed, lowercase, collapsed spaces. It never calls a model.

The families and the normalization are credited to GBrain's write gate, as the design already does. The pattern list is versioned with the code and tested against positive and negative examples per family.

### 5. Canonicalizer hook with a deterministic default; ADR-019 measures a model
`core/canonical.py` defines the hook: given a claim and the current entities and predicate vocabulary, it returns the entity id and the vocabulary predicate. The default normalizes and matches exactly.

An optional model adapter lives under `storage/canonicalizers/`, mirroring `storage/embedders/`:
- `PV_MEMORY_CANONICALIZER` selects it; `PV_MEMORY_CANONICALIZER_MODEL` and `PV_MEMORY_CANONICALIZER_THRESHOLD` tune it. ADR-019 (accepted 2026-12-08) makes the cross-encoder, at threshold 0.9, the default when the fastembed extra is installed, and exact matching the default otherwise.
- It is shipped as an extra, and core never imports it.

The model may only choose among existing entities and vocabulary predicates, or answer "new", and core validates its answer. Corroboration, supersession and currency stay deterministic: once the key is canonical, the latest `valid_from` rule decides, and no model decides what is current.

ADR-019 is decided from a measurement:
- a seeded canonicalization set in `tests/evals/`, covering paraphrased predicates, entity aliases, near-miss entities and new entities;
- at least two local candidates, run beside the default;
- results recorded in this change folder.

Candidates that need a new package are named in the measurement plan, and the package is added only with the user's approval (CLAUDE.md). One candidate can be embedding similarity through the existing fastembed extra, which needs no new dependency.

### 6. The flusher is the only store writer
`jobs/flusher.py` runs in the scheduler container. It polls `wal.sqlite` every 15 seconds and flushes when the oldest pending operation is 5 minutes old or 20 operations are pending. Both values come from the policies config (`committer.interval_minutes` and `committer.max_ops`, already in the schema and template), with those defaults; the schema gains `minimum: 1` for each. The flusher re-reads policies at each poll, so a change takes effect without a restart.

For each store with pending operations, the flusher:
1. calls `store.fetch()`;
2. runs the three-way comparison (decision 9) against `store.get()`;
3. builds one changeset with a message and trailers;
4. calls `store.apply()`;
5. appends the ledger entry, and the activity lines for the core store;
6. marks the operations `committed`.

The server and watcher only open stores read-only. An architecture test enforces this: no module outside `jobs/flusher.py` calls `apply` or the system store's commit.

The trailers follow the design:
- Op-Ids, Refs and Client;
- Superseded, when the changeset supersedes claims;
- On-Behalf-Of, from `PV_MEMORY_ON_BEHALF_OF`;
- Scope, as `sc-<client>`.

A changeset in which any operation has no Refs is refused before it reaches the port.

### 7. The system store module
The system store module is `storage/system.py`, outside the port.

It opens mem-system at `PV_MEMORY_SYSTEM_STORE` (default `/data/stores/mem-system`) and creates the Git repo if it is missing. It appends JSONL:
- the ledger at `ledger/<yyyy-mm>.jsonl`, one line per changeset: record ids, fields and content hashes;
- the access journal at `journal/<yyyy-mm-dd>.jsonl`, drained from `journal.sqlite`.

It commits with the same trailers, and pushes to `PV_MEMORY_SYSTEM_REPO` when it is set.

The flusher is its only writer. Other processes only add rows to SQLite, which keeps the design's one-writer rule.

### 8. The port's write half
`Store.apply(changeset)` takes:
- record creations;
- field edits, each with a base revision;
- a message and trailers.

It returns the new revisions and the ids of any stale records.

`storage/port.py` declares the machine-owned fields for each collection, following the design's ownership table:
- on claims: `superseded_by`, `valid_to`, `merged_into`, `evidence` (a corroboration appends to it) and the tiering fields;
- on skills: `metadata.status`, `approved_at` and `approved_rev`;
- on quarantine items: `review`.

The port refuses an edit to any other field. Body text is never machine-owned.

How each sync mode writes:
- **Files mode** (`check_then_write`): checks each base revision, writes, then re-reads each file, so a lost write can be reported.
- **Git mode:** writes, commits with the message and trailers, then runs `pull --rebase` and pushes. On rejection it retries up to three times. A rebase that touches a changeset record reports it stale.
- **Encrypted mode:** writes the plain vault folder, then encrypts each changed file and path into the bare clone with `fit.py` before committing.

The codec gains `encode`. A field edit rewrites only the frontmatter lines it changes, leaving the body and other fields byte for byte.

### 9. Conflicts are three-way in core
Each pending field edit keeps its base record. At flush time core compares base, pending and current values field by field:
- Disjoint changes merge.
- Equal changes are no conflict.
- If the same field changed to different values, the operation is held, and a conflict row is written to `wal.sqlite`.

`memory_review` lists conflicts first. Conflicts use the tools v1 verdicts, so the frozen contract is unchanged (decided 2026-12-07): `reject` keeps the user's edit and drops the held operation, `approve` re-queues it against the current base, and `change` queues the user's value.

Nothing times out or auto-resolves (no silent merges).

### 10. Verdicts write through the same log
`memory_verdict`:
1. resolves the item;
2. recomputes its revision with `content_rev` and refuses with `stale_revision` on a mismatch;
3. checks `verdicts: true` in the client's scope;
4. writes WAL operations.

What each approval writes:
- **Pin request:** creates the pinned record from the request's statement and quote, with `approved_by`, `approved_rev` and `pinned_at`. pv-memory creates the pinned record on the user's verdict, and the pinned record stays the user's to edit.
- **Skill proposal or re-approval:** sets `status: approved`, `approved_at` and `approved_rev` for the content shown.
- **Quarantine item or held inference:** creates a first-party semantic claim whose attribution names the verdict, and sets the quarantine item's `review`.

The Phase 1 rule that lapsed pins return flagged `approval: lapsed` stays unchanged here. SPEC.md asks to revisit it once re-approval exists; that revisit is task 9.2.

### 11. Feedback and checkpoints stay in SQLite
- **Feedback:** `memory_feedback` writes journal events, as recall's access events do. Activation reads them. A `wrong` or `contradicted` signal also adds a review item.
- **Checkpoints:** `memory_checkpoint` stores state in a `checkpoints` table in `journal.sqlite` with a 72-hour TTL. Expired rows are ignored on read and deleted by the flusher. Neither reaches a store, as the design's Working type says.

`memory_context` lists the open handoffs for the client's tasks.

### 12. Pin requests become a record type
`records.schema.json` gains `pin_request`: `id`, `statement`, `user_quote`, `requested_by`, `requested_at`, `review` and `sensitivity`, stored in `00-pinned/_requests/`.

Skill proposals keep the Agent Skills format in `20-procedural/_proposals/`.

## Risks / Trade-offs

- **The server and the scheduler both open `wal.sqlite` across containers** → both mount the same data volume on one host. SQLite WAL mode with busy timeouts handles it, and only the flusher updates statuses.
- **A self-identified client can claim another's name** → accepted by ADR-006. Writes are attributed, a deployment can bind any client to a credential, and the generated instructions name the client.
- **Files mode cannot stop a sync service from overwriting a fresh write** → verification after the write reports it as a conflict, never as committed.
- **A canonicalizer model mis-maps an entity, joining two people's claims** → it may only pick among existing candidates. Core validates its answer, the default stays deterministic, and ADR-019's measurement includes near-miss entities. The model never decides currency.
- **The flusher stalls (scheduler down), and the WAL and index diverge from the stores for a long time** → writes stay visible through the index. `vault-check` and the watcher report the oldest pending operation's age.
- **Instruction patterns can be phrased around** → quarantine by provenance is the main control. The detector is a second layer, and every recalled item is returned as attributed data.
- **The user's local compose mounts stores read-only** → the scheduler needs the stores read-write. The server keeps read-only mounts, and the quick start and compose example say so.

## Migration Plan

1. The template's scopes drop `credential_ref`, keeping a commented example, so a fresh or existing deployment works with self-identified clients. A deployment that sets `credential_ref` must provide the secret; startup names any that are missing.
2. The compose example mounts stores read-write for the scheduler only, and adds `PV_MEMORY_SYSTEM_STORE` and `PV_MEMORY_ON_BEHALF_OF` to `.env.example`.
3. Existing vaults need no edits. `pin_request` is a new type in an existing folder.
4. Rollback: stop the scheduler and pending writes stay in `wal.sqlite`. A server from Phase 1 ignores that file and refuses write tools again. Applied changesets are ordinary records with Git history in git modes.

## Decisions during implementation

- **Lapsed pins (task 9.2, decided 2026-12-08):** recall keeps returning a pin whose approval lapsed, flagged `approval: lapsed`, now that `memory_verdict` can re-approve it. Skills whose approval lapsed stay withheld. The Phase 1 rule and its tests are unchanged.
- **Conflict verdicts (decided 2026-12-07):** conflicts use the tools v1 verdicts (`reject`, `approve`, `change`); see decision 9.

## Open Questions

- None. ADR-019 was decided on 2026-12-08 from task 5.3's measurement.
