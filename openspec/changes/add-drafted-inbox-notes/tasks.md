# Tasks: add-drafted-inbox-notes

Starts after `add-client-integrations` is archived (done 2026-12-16, #47), because that change creates the `inbox` capability this one modifies. Write each named test first.

## 1. Records and schemas

- [x] 1.1 Make these additive schema changes:
  - `schemas/records.schema.json`: `inbox_note` gains `drafted_by`, `about` and `source_kind`, and the `id` description says it is pinned in front matter. Semantic `evidence` items match episode or inbox note ids. Add `note_quote`.
  - `schemas/config.schema.json`: add `inbox_draft` to `may_write`.
  - `vault-check` reports duplicate ids.

  Tests: `test_records__inbox_and_claim_lineage_fields__*`, `test_records__shipped_content__templates_conform`.
- [x] 1.2 In the obsidian codec:
  - `decode_at` keeps a valid pinned `inb-` id.
  - A new inbox note is written to `_inbox/<id>.md`, without a `type` line.
  - The inbox README template documents the drafted-note front matter and the archive.

  Tests: `test_inbox__note_lineage__moved_note_keeps_its_id`, `test_inbox__drafted_notes__hand_pasted_draft_recognised`.
- [x] 1.3 In the obsidian store:
  - Pin the id on every edit to an inbox note.
  - Archive settled notes to `_inbox/_settled/<year>/`, removing the old path in files, git and encrypted modes.
  - Treat a deletion and an arrival of the same id as a move.
  - `MACHINE_OWNED` gains inbox `id` and claim `verdict_rev`.

  Tests: `test_storage_port__inbox_collection__ingested_is_the_only_machine_field`, `test_storage_port__settled_inbox_notes_archived__*`.

## 2. Gate and write path

- [x] 2.1 Add `user_authored` to `core/rules.py` and route its WARN to `held` in `core/routing.py`, after the quarantine branches. Drafted lines are screened for instruction patterns. Tests: `test_write_path__user_authorship_check__*`.
- [x] 2.2 In `core/writes.py`:
  - `quoting_notes` returns the citing notes.
  - `_claim` sets `evidence` on `user_inbox` claims, and sets `note_quote`, `derived`, `client-inferred` and `pending` on drafted claims.
  - The first citation marks the note `ingested: false`, which pins its id.

  Tests: `test_inbox__drafted_claims_held__*`, `test_inbox__note_lineage__claim_cites_its_note`.
- [x] 2.3 Compute the inbox review revision from the body and the user-owned fields (`approvals.inbox_rev`). `memory_review` and `memory_verdict` both use it. Test: `test_inbox__review_revision__pinning_the_id_keeps_the_revision`.

## 3. Settling claims by the note's verdict

- [x] 3.1 In `core/verdicts.py`:
  - Approve ratifies the held citing claims still quoted, rejects the ones no longer quoted, and writes supersessions.
  - Reject rejects every citing claim and reopens what it closed.
  - Both set `ingested`.

  Tests: `test_inbox__verdict_settles_the_note__*`, `test_inbox__approval_settles_the_notes_claims__*`, `test_inbox__rejection_retracts_the_notes_claims__*`.

## 4. Drafting tool

- [x] 4.1 Add `memory_draft_note` to `schemas/tools.v1.json`, and extend `memory_review`'s description. Test: `test_tool_contract__draft_note_tool__tool_in_the_contract`, `test_tool_contract__complete_v1__contract_shape`.
- [x] 4.2 Core draft write in `core/writes.py`:
  - Gate it through `draft_engine` (`schema_valid`, `no_secret`, `scope_allows`), with the label checked against the deployment and the client's read labels.
  - Make `client_ref` idempotent.
  - Serve it from `adapters/mcp_server.py` as a thin call.
  - The template's `claude` may draft.

  Tests: `test_inbox__drafted_notes__*`, `test_tool_contract__draft_note_tool__repeated_client_ref_returns_first_receipt`.

## 5. Review, lineage and instructions

- [x] 5.1 In `core/recall.py`:
  - Inbox items carry `drafted_by`, `about`, `source_kind` and `claims` with their statuses.
  - Held claims that cite a pending note are left out of the `override` items.
  - `why` resolves `inb-` evidence and `note_quote`.

  Tests: `test_recall__inbox_review_lists_recorded_claims__*`, `test_recall__lineage_names_the_inbox_note__*`.
- [x] 5.2 Add the drafting sentence to the inbox review step in `core/instructions.py` for scopes that allow `inbox_draft`, and keep every template client within its budget. Test: `test_instructions__drafting_step__step_follows_scope`.
- [x] 5.3 Update these docs:
  - `docs/clients.md`: drafting from documents and transcripts.
  - The design doc: the Write path routing table, and the inbox section with `user_authored`, lineage and the archive.
  - `CHANGELOG.md` under Unreleased.

## 6. Verification

- [ ] 6.1 User step, end to end against a deployment with synthetic data:
  - Draft a note from a client allowed `inbox_draft` and record two claims from it.
  - Delete one line in the notes app.
  - Approve the note.
  - Confirm that:
    - one claim is recalled as first-party/derived with lineage to the note;
    - the other is rejected;
    - the note is in `_inbox/_settled/<year>/`.

  Record the results in `e2e-results.md` in this change.
