# Tasks: add-vault-foundation

- [x] 1. Extend the `Store` protocol in `storage/port.py` with `stamp()` and `capabilities()`, and define the capability names and allowed values beside it. Make `open_store` default to obsidian and name the available backends when it refuses one.
- [x] 2. Move `storage/vault.py` into `storage/backends/obsidian/`; implement `stamp()`, `capabilities()` and the missing-config refusal on `ObsidianGitStore`. Records are identified by `id`, never by file name.
- [x] 3. Finish the codec's decode: aliased wikilinks, list-valued link fields, body preserved.
- [x] 4. Implement the runtime rules in `core/records.py`: schema stamp, config validation, and required-field checks that skip and report unusable records.
- [x] 5. Implement `vault-check` as one core function that opens the store through `open_store` and returns layered findings; the CLI prints them and sets the exit code.
- [x] 6. Implement the conformance checks used only by tests: flatness, the Agent Skills format, secrets in shipped content (reusing `core/scrubber.py`) and claim naming.
- [x] 7. Implement `jobs/watcher.py` through the obsidian backend: check every 2 minutes, log change-to-check lag.
- [x] 8. Rename existing `test_vault__*`, `test_core_architecture__backend_neutral_core__*` and the scrubber's vault test to their new capability prefixes, extend the architecture test to flag `yaml` imports in core, and write every named test in `specs/storage-port`, `specs/records` and `specs/backends/obsidian`; all pass.
- [x] 9. Add `pv-memory watch [--once] <paths…>` to the CLI as the watcher's entry point; it calls `jobs/watcher.py`. Test: `test_obsidian__change_detection__watch_command_once`.
- [x] 10. Per ADR-005, rename the backend to `obsidian` with files and git sync modes, one fixed profile each; detect file changes by modification time in files mode; fast-forward the server's clone in git mode and never merge one that diverged. Tests: `test_obsidian__sync_modes__*`, `test_obsidian__change_detection__*`, `test_storage_port__capability_profile__profile_complete`.
- [x] 11. Write `docs/setup-obsidian.md` for both sync modes per ADR-005, with copying the dashboards into `_system/dashboards/` as an optional step.
- [x] 12. Add encrypted mode: read remotes encrypted by the Fit plugin, byte-compatible with Fit's `src/encryption.ts`; decrypt each pulled tree into the vault folder from a bare clone, refuse to open without a password, refuse a password that decrypts nothing, skip paths that would leave the folder. Encrypt functions ship for the Phase 2 write path. Tests: `test_obsidian__encrypted_mode__*`.
- [x] 13. User step: choose a sync mode, create the mem-core, mem-episodes and mem-system vaults from `vault-templates/` and run the gate measurement.
