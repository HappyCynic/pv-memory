# Tasks: add-onboarding

Starts only after `add-read-tools` and `add-memory-write-path` are archived. The deltas in `specs/` were re-based on `openspec/specs/` on 2026-12-11 (after `add-bearer-tokens`), and `openspec validate add-onboarding --strict` passes. If this list grows past about ten tasks per slice when re-based, split it (SPEC.md).

## 1. Labels as deployment data

- [x] 1.1 User step: choose where the label list lives (design Open Questions: `scopes.md`, `policies.md` or a new `_system/labels.md`) and record the decision with its date in design.md. Verify: design.md has no open question left.
- [x] 1.2 Add the label list (`{name, description}` entries plus `default`) to `schemas/config.schema.json` and the template's `_system/scopes.md` as a `labels:` block (decided 2026-12-11); replace the label enums in `read_labels` and in `schemas/records.schema.json` with the label-name pattern; fall back to the six template labels when a store has no list. Tests: `test_records__deployment_label_list__template_list_loads`, `test_records__deployment_label_list__deployment_adds_a_label`, `test_records__shipped_content__templates_conform`.
- [x] 1.3 Replace the `Sensitivity` enum with label strings; cross-check `read_labels` and `default` against the list at store open; make a record with an undefined label unusable (`label_undefined`, error) instead of reading as personal, and read a missing label as the deployment's default. Tests: `test_records__deployment_label_list__undefined_read_label_refused`, `test_records__undefined_record_labels_skipped__unknown_label_skipped`, `test_recall__quarantine_and_scope_exclusion__*`.
- [x] 1.4 Generated instructions and the probe runner use the deployment's labels and default instead of `PIN_DEFAULT_SENSITIVITY` and the enum. Tests: `test_instructions__*`, `uv run pv-memory probes` scores unchanged on the template.
- [x] 1.5 Add the optional `built_in_memory` setting (`keep_out` | `allowed`) to client scopes in `schemas/config.schema.json`; set `allowed` on `claude` in the template to show it; generate the built-in memory step in `core/instructions.py` from the setting, reading an absent setting as `keep_out`, instead of the fixed line (ADR-002). Tests: `test_instructions__generated_from_config__*`, `test_records__shipped_content__templates_conform`.
- [x] 1.6 Add the optional per-client `default_label` (added 2026-12-11 after the live onboarding test): a client's unlabelled writes take it; it must be a defined label the client reads. Tests: `test_records__client_default_label__*`.

## 2. Live configuration

- [x] 2.1 Hold the configuration in `Memory` as one snapshot with its revision; reload it when a configuration changeset is applied or the change feed reports an arrival under `_system/`; keep the last valid snapshot and report `config_invalid` when a reload fails. Tests: `test_configuration__live_configuration__approved_scope_change_live`, `test_configuration__live_configuration__broken_hand_edit_ignored`.

## 3. Proposals and approval

- [x] 3.1 Add the configuration checks to the closed vocabulary in `core/rules.py` (`config_not_permitted`, `config_invalid`, `label_in_use`, `label_is_default`, `label_defined`) and a core module that validates a list of operations against a copy of the configuration. Tests: `test_configuration__propose_a_change__invalid_change_refused`, `test_configuration__label_removal_blocked_while_in_use__removal_refused`, `test_configuration__label_removal_blocked_while_in_use__default_label_protected`, `test_core_architecture__rules_engine__*`.
- [x] 3.2 File a valid proposal as a pending `config_change` review item with its revision (operations plus base configuration revision), the user's quote and `affects_proposer`; refuse proposals without a quote or from clients without `verdicts: true`. Tests: `test_configuration__propose_a_change__proposal_filed_not_applied`, `test_configuration__propose_a_change__missing_quote_refused`, `test_configuration__own_scope_changes_flagged__self_widening_flagged`.
- [x] 3.3 Apply an approved `config_change` through `memory_verdict`: re-validate, write the configs as one attributed changeset, reload; refuse a stale revision; leave skipped items pending. Tests: `test_configuration__approval_applies_the_change__*`.
- [x] 3.4 Relabel operation: one review item listing every record; approval supersedes each record with a copy carrying the new label, and sets `approved_rev` on relabelled pins and approved skills from the verdict. Test: `test_configuration__label_removal_blocked_while_in_use__relabel_then_remove`.

## 4. Tools and contract

- [x] 4.1 Add `memory_config` and `memory_configure` to `schemas/tools.v1.json` with the approval rule in their descriptions, add `config_change` to `memory_review`'s `kinds`, refresh the snapshot, and serve both tools from `adapters/mcp_server.py` as thin calls into core. Tests: `test_tool_contract__configuration_tools__*`, `test_tool_contract__configuration_review_items__config_change_in_review`, `test_recall__review_queue__configuration_proposals_after_pin_requests`, `test_configuration__read_configuration__*`, `test_tool_contract__complete_v1__contract_shape`.

## 5. Onboarding

- [x] 5.1 Generate the `onboarding` MCP prompt from the configuration and the client's scope in core, and serve it; low-trust clients get the short refusal text. When it covers adding a client, it tells the user that the client also needs a token listing it in the server config file (ADR-020). Tests: `test_onboarding__onboarding_prompt__*`.
- [x] 5.2 Ship the onboarding marker in the template, remove it on the first applied configuration change or detected hand edit, and report `onboarding: "pending"` from `memory_context` while it is present. Tests: `test_onboarding__onboarding_status__*`.
- [x] 5.3 Write `docs/quick-start.md` (image, compose files per sync mode, `.env`, stores, first client, hand-off to onboarding); trim `README.md` and `docs/setup-obsidian.md` to link to it; update the design doc's Client integration and Security sections for configuration through proposals. Tests: `test_onboarding__deployment_quick_start__*`.
- [x] 5.4 Make onboarding end by installing each client's account-level instructions (added 2026-12-11 at the user's request): the final topic, each client's `memory://instructions/<client>` with its revision in the guide, the resource rendered from the live configuration, and the guide in `memory_config`. Tests: `test_onboarding__onboarding_prompt__account_instructions_listed`, `test_onboarding__onboarding_prompt__guide_in_memory_config`, `test_instructions__revision_and_surfaces__resource_matches_cli`.
- [x] 5.5 Fix the second live run's findings: refuse an operation whose key the config schema does not define (`test_configuration__propose_a_change__unknown_key_refused`); serve `memory://instructions/<client>` on the server's own thread (`test_instructions__revision_and_surfaces__resource_served_after_tools`).

## 6. Verification

- [x] 6.1 End to end against a local Docker deployment of the template: onboard from Claude Code by conversation, approve each proposal, and confirm recall follows the new configuration without a restart. Record the transcript summary and results in this change folder.

## Workflow follow-up

- Add `add-onboarding` to the change order in SPEC.md as a Phase 2 change after `add-memory-write-path` (done when this proposal was written).
- Archive with `/opsx:archive` when the tasks pass.
