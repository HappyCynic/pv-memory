# Tasks: add-vault-foundation

- [ ] 1. Extend the `Store` protocol in `storage/port.py` with `stamp()` and `capabilities()`, and define the capability names and allowed values beside it. Make `open_store` default to obsidian-git and name the available backends when it refuses one.
- [ ] 2. Move `storage/vault.py` into `storage/backends/obsidian_git/`; implement `stamp()`, `capabilities()` and the missing-config refusal on `ObsidianGitStore`. Records are identified by `id`, never by file name.
- [ ] 3. Finish the codec's decode: aliased wikilinks, list-valued link fields, body preserved.
- [ ] 4. Implement the runtime rules in `core/records.py`: schema stamp, config validation, and required-field checks that skip and report unusable records.
- [ ] 5. Implement `vault-check` as one core function that opens the store through `open_store` and returns layered findings; the CLI prints them and sets the exit code.
- [ ] 6. Implement the conformance checks used only by tests: flatness, the Agent Skills format, secrets in shipped content (reusing `core/scrubber.py`) and claim naming.
- [ ] 7. Implement `jobs/watcher.py` through the obsidian-git backend: fetch every 2 minutes, log commit-to-fetch lag.
- [ ] 8. Rename existing `test_vault__*`, `test_core_architecture__backend_neutral_core__*` and the scrubber's vault test to their new capability prefixes, extend the architecture test to flag `yaml` imports in core, and write every named test in `specs/storage-port`, `specs/records` and `specs/backends/obsidian-git`; all pass.
- [ ] 9. Write `docs/setup-devices.md` for desktop and mobile devices per ADR-005, with copying the dashboards into `_system/dashboards/` as an optional step.
- [ ] 10. User step: create the mem-core, mem-episodes and mem-system private repos from `vault-templates/` and run the gate measurement.
