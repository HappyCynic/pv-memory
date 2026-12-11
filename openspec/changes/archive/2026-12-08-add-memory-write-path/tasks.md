# Tasks: add-memory-write-path

Each task is done when its named tests exist and pass, ruff is clean, and mypy passes for the modules it touches.

## 1. Identity and scopes

- [x] 1.1 Make `credential_ref` optional in `schemas/config.schema.json`. Drop it from the template's scopes, keeping a commented example, and drop the `chatgpt` plan comment (ADR-001). Read each secret from the environment variable `credential_ref` names, or from the file `<credential_ref>_FILE` names, and report missing secrets by name at startup. Tests: `test_scopes__credentials_stay_outside_the_store__missing_secret_reported`, `test_records__shipped_content__templates_conform`.
- [x] 1.2 Add core identity resolution (design decision 1): the adapter passes the `Authorization` bearer value and the claimed client or handle, and core resolves it. Add the `credential_required` and `unknown_credential` checks to the closed vocabulary. Bind each handle to its client. Keep credentials out of logs, the journal and the ledger. Tests: `test_scopes__client_identity__*`, `test_scopes__handles_follow_identity__borrowed_handle_refused`, `test_scopes__write_scope__unknown_client_refused`.

## 2. Write gate and routing

- [x] 2.1 Add `core/patterns.py`: the four instruction-pattern families over normalized text, bounded and model-free, with positive and negative examples per family. Tests: `test_write_path__instruction_pattern_detection__*`.
- [x] 2.2 Wire the write gate in `core/rules.py`: schema, `no_secret`, `not_mastered`, `scope_allows`, `has_user_quote` (overridable), `first_party_source`, `no_instruction_pattern` and the new `attachments_exist`. Add `core/routing.py` for the routing table. Add the `pin_request` record type to `schemas/records.schema.json`. Tests: `test_write_path__write_gate__*`, `test_write_path__routing__*`, `test_scopes__write_scope__read_only_client_refused`, `test_scopes__write_scope__any_client_may_be_read_only`, `test_core_architecture__closed_check_vocabulary__*`.

## 3. Write-ahead log

- [x] 3.1 Implement `storage/wal.py`: `wal.sqlite` in `PV_MEMORY_DATA_DIR` with operations, statuses, Refs and base records, unique per client by `client_ref`. Write the index overlay marked `pending_commit`, and re-apply pending and held operations after startup or an index rebuild. Tests: `test_write_path__read_your_writes__visible_before_flush`, `test_write_path__read_your_writes__idempotent_by_client_reference`.

## 4. The port's write half

- [x] 4.1 Add `apply(changeset)` and the machine-owned fields for each collection to `storage/port.py`. Add the codec's `encode`, with field edits that keep the body and other fields byte for byte, and files-mode apply that checks the base revision, writes, then re-reads each file. Tests: `test_storage_port__apply_a_changeset__*`, `test_storage_port__body_text_untouched__user_field_edit_refused`, `test_obsidian__encoding__*`, `test_obsidian__claim_naming__*`.
- [x] 4.2 In git and encrypted modes: commit each changeset with its message and trailers, then pull, rebase and push, retrying up to three times when the remote moved. In encrypted mode, encrypt paths and contents into the bare clone with `fit.py` and name the files pv-memory creates by record id alone. Tests: `test_obsidian__commits_in_git_modes__*`, `test_obsidian__encrypted_writes__fit_reads_what_the_flusher_wrote`.

## 5. Canonicalization (ADR-019)

- [x] 5.1 Add the canonicalizer hook in `core/canonical.py`, with the deterministic default. A duplicate becomes a corroboration. A same-key, cardinality-one claim with a different value becomes a superseding claim that closes the old window; the old value never changes. Tests: `test_write_path__canonicalization__*`.
- [x] 5.2 Add `storage/canonicalizers/` with `open_canonicalizer`, selected by `PV_MEMORY_CANONICALIZER` (`none` by default) and `PV_MEMORY_CANONICALIZER_MODEL`. Core never imports a canonicalizer module, and core validates the model's answer against the candidates. Seed a canonicalization set from a generator in `tests/evals/`: paraphrased predicates, entity aliases, near-miss entities and new entities. The user reviews the set before any model runs. Tests: `test_write_path__canonicalization__model_free_default`, `test_core_architecture__thin_front_ends__*`.
- [x] 5.3 Measurement task, proved by the recorded result. Run the set with at least two local candidates beside the deterministic default. One candidate can be embedding similarity through the existing fastembed extra. Ask the user before adding any package a candidate needs. Record accuracy per category, the false-merge rate on near-miss entities, and the time per claim in `canonicalizer-comparison.md`. The user then decides ADR-019.

## 6. Flusher and attribution

- [x] 6.1 Implement the system store module in `storage/system.py`. It creates mem-system at `PV_MEMORY_SYSTEM_STORE` when the repo is missing, appends the ledger and the access journal as JSONL, commits with trailers, and pushes when `PV_MEMORY_SYSTEM_REPO` is set. Test: `test_write_path__attribution__system_store_created_when_missing`.
- [x] 6.2 Implement `jobs/flusher.py` in the scheduler. It flushes when the oldest pending operation reaches `committer.interval_minutes` or pending operations reach `committer.max_ops` (policies config, 5 and 20 by default; add `minimum: 1` to both in `schemas/config.schema.json`), applies one changeset per store, refuses a changeset with no Refs, appends the activity record, and retries refused changesets. Add the one-writer architecture test. Extend `test_scopes__client_identity__credentials_never_logged` to the ledger and the activity record. Tests: `test_write_path__flushing__*`, `test_write_path__attribution__*`, `test_core_architecture__one_writer__server_never_writes_a_store`.

## 7. Conflicts

- [x] 7.1 Implement the three-way, field-by-field comparison at flush time, with held operations and conflict rows, the conflict verdicts (`keep_mine`, `take_theirs`, `change`), and lost-write verification on `check_then_write` backends. Tests: `test_conflicts__*`.

## 8. Write tools

- [x] 8.1 Serve `memory_remember`, `memory_supersede` and `memory_log_episode` as thin calls into core. Attachment ids must exist. Keep `memory_forget` on `phase_not_enabled`. Tests: `test_write_path__write_tools__explicit_supersede`, `test_write_path__write_tools__episode_appended`, `test_write_path__write_tools__attachment_ids_only`, `test_core_architecture__agent_readable_refusals__*`, `test_tool_contract__complete_v1__contract_shape`.
- [x] 8.2 Serve `memory_feedback`, which writes journal events and adds a review item for `wrong` or `contradicted`. Serve `memory_checkpoint`, a `checkpoints` table with a 72-hour TTL. Open handoffs appear in `memory_context`. Tests: `test_write_path__write_tools__feedback_recorded`, `test_write_path__write_tools__checkpoint_handed_off`.
- [x] 8.3 Serve `memory_verdict`: pin requests, skill proposals and re-approvals, quarantine items, held inferences and feedback items. Add the `stale_revision` check, and extend `memory_review` to the write-path kinds in the order the recall delta gives. Tests: `test_write_path__verdicts__*`, `test_recall__review_queue__*`.

## 9. Documentation and decisions

- [x] 9.1 Update the design doc and the deployment files:
  - Write path: the WAL file, the flusher thresholds in policies, the canonicalizer hook and ADR-019.
  - Client integration: no plan-specific write claims (ADR-001).
  - Security: identity per ADR-006.
  - `.env.example`: `PV_MEMORY_SYSTEM_STORE`, the credential secrets and `PV_MEMORY_CANONICALIZER`.
  - Compose example: stores read-write for the scheduler only.

  Verify: `test_core_architecture__server_configuration__*` still passes, and a review of the design doc shows no plan-specific claims.
- [x] 9.2 User step. With re-approval now possible, revisit whether lapsed pins should be withheld like lapsed skills (SPEC.md, Phase 2). Record the decision with its date in design.md, and if it changes behavior, add its test here before archiving.

## 10. Verification

- [x] 10.1 End to end against a local Docker deployment in files mode with a synthetic vault:
  - From Claude Code: remember a claim, supersede it, log an episode, file a pin request and approve it through `memory_review`.
  - Confirm each write is visible before the flush, is in the vault after it, appears in the ledger with trailers, and is in the activity record.
  - Edit the same claim field in the vault and through a verdict, and confirm a conflict waits for the user.

  Record the results in this change folder.

## Workflow follow-up

- Update `SPEC.md` for the three Phase 2 slices (`add-memory-write-path`, `add-client-scopes`, `add-client-integrations`), and record that the residency check waits for ADR-011.
- Fold ADR-002 into `add-onboarding` with `/opsx:update`: onboarding asks which clients to configure, what restrictions each has, and what each keeps in built-in memory, and the generated instructions carry the answer instead of the fixed "Keep personal facts out of built-in memory." line.
- The Phase 2 gate (a week of real use with zero unresolved conflicts and quote discipline ≥ 90%) is measured after the last Phase 2 slice, not here.
- Archive with `/opsx:archive` when the tasks pass.
