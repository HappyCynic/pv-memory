# Design: add-onboarding

## Context

See proposal.md for why. The state this design starts from:

- Configuration lives in three `_system/` configs (scopes, authorities, policies) in the core store, read through `Store.read_config` and validated by `records.config_problems` against `schemas/config.schema.json`. `core/sync.serving()` reads them once when the server starts.
- Sensitivity labels are a closed enum in three places: `core/types.Sensitivity`, `schemas/records.schema.json` and `schemas/config.schema.json` (`read_labels`). `records.sensitivity_of` maps an unknown label to `DEFAULT_SENSITIVITY` (personal), silently. The tools v1 contract already accepts any label name.
- The read gate's `in_read_scope` check in `core/rules.py` tests membership of the record's label in the client's `read_labels`; nothing else in code special-cases a client or a label.
- Pins and skills already have content-pinned approval (`approvals.approvable_text`, `content_rev`), and `memory_review` / `memory_verdict` already define the one-question review flow. This change adds a third kind of approvable item.
- This change depends on `add-memory-write-path`, which supplies the write-ahead log, changesets with trailers, the port's write half and `memory_verdict` with `stale_revision`, and on `add-bearer-tokens`, which authenticates every call with a bearer token that allows a set of client names (ADR-020). Anything below that relies on those pieces names them as given, not as work in this change.

## Goals / Non-Goals

**Goals:**
- Every configuration change a user can make by hand-editing `_system/` can also be made by approving an agent's proposal.
- The label list, its descriptions and its default are deployment data, with the template's six labels as the starting point.
- Configuration is live: approved changes and valid hand edits apply on the next call.

**Non-Goals:**
- Configuring backends, sync modes, credentials, ports or anything in `.env`. Those stay in the deployment quick start, because they must be right before any client can connect.
- Tokens. A proposal can add a client's scope, but a call can claim that client only through a token whose allow list names it, and tokens live in the server config file (`config/pv-memory.yaml`), outside every store, where no proposal reaches (ADR-020). The onboarding prompt tells the user to add the new client to a token.
- Residency (ADR-011) and the work store (ADR-008); both stay open decisions.
- Editing records' content through configuration. A relabel is the only record change a configuration proposal makes.

## Decisions

### 1. Placement: Phase 2, after the write path (decided 2026-11-19)
Proposals are writes and must be attributed to an authenticated client. Before Phase 2, any caller could claim any client name; now every call carries a bearer token that allows only the names its allow list holds (ADR-020), so a proposal is filed by a client the deployment let in under that name. The deltas were re-based on the specs on 2026-12-11, after `add-memory-write-path` and `add-bearer-tokens` were archived.

### 2. Who may configure: clients with `verdicts: true` (decided 2026-11-19)
The same flag gates reading the configuration (`memory_config`), proposing (`memory_configure`) and the `onboarding` prompt (confirmed 2026-11-19). No new scope flag. A client that may record verdicts is already one the user trusts to carry approvals, and a client that may not would only reach configuration through a user who can use another client.
*Alternative considered:* a separate `may_configure` flag; not chosen, by decision.

### 3. Two new tools (decided 2026-11-19)
`memory_config` (read) and `memory_configure` (propose). Proposals are applied by the existing `memory_verdict`, and listed by the existing `memory_review` with a new kind, so the user has one review flow for pins, skills and configuration.
*Alternative considered:* carrying proposals in an optional field of `memory_remember`; not chosen, by decision. The names are this design's choice and can change before the contract test is written.

### 4. A proposal is a list of operations, not a replacement file
A change is a list of operations, each `{op: set | add | remove, key, value}`, where `key` addresses a config and a key path (named `key`, not `path`, because the contract keeps backend-like identifiers out), such as `scopes/clients/chatgpt/read_labels` or `scopes/labels/kids`, plus one `relabel` operation `{op: relabel, from, to, records}`. The proposal records the configuration revision it was made against.
- **Why:** each operation can be validated on its own, stated in plain language in the review item, and checked against the current configuration at approval time.
- **Revision:** the item's revision is `content_rev` over the operations and what each operation's target (its key, or for a relabel the label list) holds now, so a change to anything the proposal touches between showing and approving makes the verdict stale, while approving another proposal that touches other keys does not (changed 2026-12-11 after the end-to-end run, where a whole-configuration revision forced re-approval after every approval). Approval re-validates the whole configuration either way.
- *Alternative:* whole-file replacement; rejected because the user would have to review a YAML diff and a concurrent hand edit would be silently overwritten (no silent merges).

### 5. Validation runs twice and goes through the rules engine
New checks join the closed vocabulary in `core/rules.py`: `config_not_permitted`, `config_invalid`, `has_user_quote` (existing), `label_in_use`, `label_is_default`, `stale_revision` (existing, from the write path) and `label_defined` (the read gate's check that a record's label exists). A proposal is validated when it is filed and again, against the configuration as it is then, when it is approved. Validation applies the operations to a copy and runs `records.config_problems` and the cross-config checks on the result, so a proposal can never leave the store unopenable.

### 6. Relabels supersede (decided 2026-11-19)
Records are never rewritten in place, so approving a relabel writes, for each listed record, a new record with the same content and the new label that supersedes the old one (a new claim id for claims). A relabel request is one review item that lists every record it changes (decided 2026-11-19). Two consequences:
- Historical recall shows both versions, distinguishable by label and `valid_from`; current recall shows only the new one.
- A relabelled pin is a new pin whose `approved_rev` is set from the relabel verdict, because the user approved that exact content when approving the item. A relabelled skill keeps its status and gets a new `approved_rev` for the same reason.

### 7. Undefined labels make a record unusable (decided 2026-11-19)
A record whose label is not in the list joins the existing "unusable records skipped" path: core leaves it out, and `vault-check` reports `label_undefined` as an error. `sensitivity_of` stops falling back silently; only a missing label reads as the default. Proposals cannot create this state, so it comes only from hand edits, where a loud error is the quickest way to catch a typo.

### 8. Labels as data
`Sensitivity` becomes a plain string. The label list is `{name, description}` entries plus `default`, validated by the config schema; record and contract schemas take a label-name pattern, and the cross-check that a name is defined runs in core at store open (config) and record read (records). Descriptions exist for the onboarding conversation: the agent explains each label to the user in the deployment's own words.

### 9. Live configuration
`Memory` holds the configuration with its revision instead of reading scopes once. The configuration is reloaded when the write path applies a configuration changeset, and when the change feed reports an arrival under `_system/`. A reload that fails validation keeps the last valid configuration and reports the failure through the watcher's log and `vault-check`, so a broken hand edit never takes the server down or widens a scope.

### 10. Onboarding is a generated prompt
The `onboarding` prompt is generated, like client instructions, from the configuration and the calling client's scope (the invariant against fixed instruction text applies). It lists the topics to cover, the current values and the label descriptions, and tells the agent to ask one topic at a time, restate each answer as a proposal, and have the user approve it in `memory_review`. `memory_context` reports `onboarding: "pending"` until the configuration first changes, using a marker the template ships and the first applied change removes.
*Alternative:* the server running the interview as a state machine; rejected, because the client's model is better at conversation and the server only needs to validate what comes out of it.

### 11. Deployment quick start replaces scattered setup steps
A new `docs/quick-start.md` covers only what must exist before a client can connect: image, compose files and overlays per sync mode, `.env` settings, mounting or syncing the stores, the loopback default and the gateway warning, and connecting a first client. `docs/setup-obsidian.md` keeps backend-specific detail and links from it. A test keeps the quick start, `.env.example` and the settings the code reads in step.

### 12. Built-in memory is a per-client scope setting (ADR-002, accepted 2026-11-19)
Each client's scope gains an optional `built_in_memory` setting, the user's answer to "may this client also keep facts about you in its own memory?":
- `keep_out` (the default, and the reading when the setting is absent): the instructions tell the client to keep personal facts out of its built-in memory, as every client is told today.
- `allowed`: the instructions say nothing against built-in memory; they still name pv-memory as the system of record.

The onboarding prompt asks about it for each client, beside the client's restrictions. Restrictions need no new setting: `write_mode`, `may_write`, `read_labels` and `verdicts` already express read-only, quarantine-only, the types a client may write, what it may read and whether it may approve (ADR-001).
- **Why a closed set of values:** text from configuration would go straight into instructions every client follows, so a configuration edit could inject instructions. A closed set keeps the generated text owned by `core/instructions.py`, as the invariant requires.
- **Why `keep_out` by default:** existing deployments keep their behavior with no edit.
- *Alternatives:* a middle value (for example, style preferences in built-in memory, facts in pv-memory only) can be added later as another value; free text per client was rejected for the reason above.

## Risks / Trade-offs

- [A trusted client proposes widening its own access, and the user approves without reading] → the item is marked `affects_proposer` and its statement says so in plain words; approval still needs the revision the user was shown.
- [Relabelling many records creates many superseding records and history noise] → one review item per request, and the statement gives the count; history noise is the accepted cost of immutable records (decided).
- [Live reload races with a request in flight] → a request uses one configuration snapshot from start to end; the reload swaps the snapshot atomically.
- [A hand edit and an approved proposal touch the same key] → the proposal's base revision makes the verdict stale; the user re-reviews against the new state, never a silent merge.
- [Removing a label the user forgot is in use elsewhere, such as a backend's residency list] → `label_in_use` also counts residency and blob-store label lists once ADR-011 adds them.

## Migration Plan

- Existing stores need no edits: when the label list is absent, the template's six labels with default `personal` are used, and `vault-check` suggests adding the list explicitly.
- The template ships the explicit list and the onboarding marker.
- Rollback: a deployment can delete the label list to return to the six built-in labels, as long as no record uses another label.

## Decisions made at implementation

- **The label list lives in `_system/scopes.md` (decided 2026-12-11).** A `labels:` block beside `clients:`, with each label's `name` and `description` and a `default`. Labels exist to be granted, so the list sits with the `read_labels` that name them: a typo in a client's `read_labels` is caught within one file, and a proposal that adds a label and grants it edits one config as one approval. The block is optional; without it the template's six labels apply, so existing stores need no new file. Alternatives: a new `_system/labels.md` (tidier as the list grows, but every label change touches two files and a missing fourth config needs special handling) and `policies.md` (tuning values, the calibration job's file). Operation paths address it as `scopes/labels/<name>`.
- **One change, not split (decided 2026-12-11).** The task list stays at 15 tasks in one change and one PR.
- **The contract additions are confirmed (2026-12-11):** `memory_config`, `memory_configure`, and `config_change` as one more value of `memory_review`'s `kinds`.
- **Config notes are rewritten with ruamel.yaml (decided 2026-12-11).** An approved change rewrites only the fenced `yaml` block of `_system/<config>.md`, round-trip, so comments, key order and quoting survive and a one-line change is a one-line diff; hand-aligned spacing inside flow mappings is not kept. ruamel.yaml is a new dependency and runs locally.
- **Configuration proposals take `approve`, `change`, `reject` and `skip` (2026-12-11).** `change` approves a revised list of operations given in the verdict's `change` field; `reject` closes the proposal (without it a proposal could only stay pending).
- **Operations name their target with `key`, not `path` (2026-12-11),** because the contract test keeps backend-like identifiers out of tool inputs.
- **Relabel moves claims only (2026-12-11).** Claims are superseded by relabelled copies; a pin, reference or other record still carrying the label is named in the refusal for the user to relabel in the notes app, since only claims have a supersession link. Superseded claims no longer count toward `label_in_use`.
- **Configuration conflicts are compared leaf by leaf.** A hand edit to another key of the same config merges; the same key changed both ways is held and listed as a conflict, as for records.

- **Onboarding ends by installing each client's instructions (2026-12-11, at the user's request).** The guide's last topic gives the user each client's generated account-level instructions to paste, listing `memory://instructions/<client>` with its revision, since a resource template is not listed by clients; it says to reinstall when a change affects that client. The server renders that resource from the live configuration (the index), so an approved change shows before the flush; the CLI still renders from the store. The index keeps each config's own key order, so generated text follows the order the user wrote.
- **`memory_config` carries the onboarding guide** (2026-12-11), because agents in some clients cannot fetch MCP prompts.

## Open Questions

- None.
