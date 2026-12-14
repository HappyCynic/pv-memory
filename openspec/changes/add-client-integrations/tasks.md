# Tasks: add-client-integrations

Phase 2 slice 3 of 3. It starts after `add-onboarding` is archived (2026-12-11). A task is done when its named tests exist and pass, ruff is clean and mypy passes. The Phase 2 gate (a week of real use) starts after this change is archived and the user confirms it.

## 1. Inbox notes

- [ ] 1.1 Add the `inbox_note` definition to `schemas/records.schema.json`, the `inbox_note` collection to `MACHINE_OWNED` (`ingested` only), and decoding of `_inbox/*.md` (except `README.md`) to the obsidian codec: id `inb-` plus a path hash, body as text, frontmatter `sensitivity` and `ingested`. `edit_fields` must add frontmatter to a note without any and keep its body byte for byte. Tests: `test_inbox__inbox_notes_read__plain_note_read`, `test_inbox__inbox_notes_read__readme_and_files_excluded`, `test_storage_port__inbox_collection__ingested_is_the_only_machine_field`, `test_records__shipped_content__templates_conform`.
- [ ] 1.2 Add review kind `inbox` after `config_change` in `core/recall.py`: pending notes within read labels (the default label when unlabelled), with verdicts `approve`, `reject` and `skip`, counted in `pending_review`. Add `inbox` to `memory_review.kinds` in `schemas/tools.v1.json` and refresh the contract snapshot. Tests: `test_inbox__pending_notes_reviewed__pending_note_listed`, `test_inbox__pending_notes_reviewed__label_limits_the_queue`, `test_recall__inbox_notes_in_the_review_queue__*`, `test_tool_contract__inbox_review_items__inbox_note_in_review`.
- [ ] 1.3 Inbox verdicts in `core/verdicts.py`: `approve` and `reject` queue an `ingested: true` edit against the revision the user saw, which the flusher applies; `skip` does nothing; a stale revision is refused. Tests: `test_inbox__verdict_settles_the_note__*`.
- [ ] 1.4 Add the `inbox_quote_found` check to the closed vocabulary in `core/rules.py`, in the write gate and not overridable. A `user_inbox` claim passes only when its trimmed quote is in a pending note the writer can read. Triage follows scope for every client, none special-cased by name. Tests: `test_inbox__inbox_claims_quote_a_pending_note__*`, `test_inbox__triage_follows_scope__*`, `test_core_architecture__rules_engine__*`.
- [ ] 1.5 Inbox step in `core/instructions.py` for clients that may record verdicts and write, within the 1,500-character budget; mirror it in the `pv-memory-protocol` skill (both copies). Tests: `test_instructions__inbox_step__review_step_covers_the_inbox`, `test_instructions__generated_from_config__template_vault_fits_every_client`.

## 2. Claude Code plugin

- [ ] 2.1 `session_start.py` reads `PV_MEMORY_CLIENT` (default `claude-code`); add tests for both hooks run as subprocesses with synthetic input and transcripts. Tests: `test_claude_code_plugin__session_start_context__*`, `test_claude_code_plugin__stop_nudge__*`.
- [ ] 2.2 Add the repository-level `.claude-plugin/marketplace.json`, check the install steps against the current Claude Code plugin docs, update the plugin README, and test that the manifest and hooks are valid and the skill copy matches. Tests: `test_claude_code_plugin__installable_plugin__*`.

## 3. Dashboards

- [ ] 3.1 Add `missing_views()` and `Changeset.views` to the port. The obsidian backend reports and installs missing dashboards only with `PV_MEMORY_OBSIDIAN_DASHBOARDS=install`, never replacing an existing file. The flusher applies one attributed changeset (`Refs: dashboards`, `Client: pv-memory`) when any are missing. Document the setting in `.env.example` and `docs/quick-start.md`. Tests: `test_storage_port__views_installed_through_a_changeset__off_by_default`, `test_obsidian__dashboard_install__*`, `test_obsidian__optional_dashboards__*`.

## 4. Connecting Claude and wrap-up

- [ ] 4.1 Write `docs/clients.md` with the Claude section (custom connector, `Authorization: Bearer` header, client name, onboarding, generated instructions), point the design doc's Client integration section to it, and update `SPEC.md` (change table; Phase 2 outcome "clients connected by scope, live-tested with Claude"). Tests: `test_client_connections__claude_connection_guide__*`.
- [ ] 4.2 User step: connect Claude to a test deployment, following `docs/clients.md`, with synthetic data. Add a note through the inbox, ingest it from Claude, and approve it. Install the plugin in Claude Code. Record the results in `e2e-results.md` in this change.
