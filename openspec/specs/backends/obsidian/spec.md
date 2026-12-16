# backends/obsidian Specification

## Purpose
The obsidian backend stores memory as Markdown with flat YAML frontmatter in Obsidian vault folders. It decodes records, reads config, ships optional dashboards, and keeps vaults current in files, git or encrypted (Fit-compatible) sync mode, logging how late changes arrive.

## Requirements

### Requirement: Codec
THE SYSTEM SHALL decode each Markdown record into a canonical record: frontmatter fields become fields, a wikilink in a link field becomes the linked record id, and the text after the frontmatter becomes the body.

#### Scenario: Wikilink subject decoded
- **WHEN** a claim's frontmatter has `subject: '[[jane-doe]]'`
- **THEN** the decoded record has `subject: jane-doe`
- Proof: `test_obsidian__codec__wikilink_subject_decoded`

#### Scenario: Aliased wikilink decoded
- **WHEN** a claim's frontmatter has `subject: '[[jane-doe|Jane]]'`
- **THEN** the decoded record has `subject: jane-doe`
- Proof: `test_obsidian__codec__aliased_wikilink_decoded`

#### Scenario: Body preserved
- **WHEN** a claim has notes the user wrote below the frontmatter
- **THEN** the decoded record's `body` holds that text unchanged
- Proof: `test_obsidian__codec__body_preserved`

### Requirement: Config blocks
THE SYSTEM SHALL read the authorities, policies and scopes config from the first fenced `yaml` block of `_system/authorities.md`, `_system/policies.md` and `_system/scopes.md`, and the schema stamp from the frontmatter of `_system/policies.md`. WHEN one of these files is missing, THE SYSTEM SHALL refuse to open the store and name the file.

#### Scenario: Missing config refused
- **WHEN** `_system/scopes.md` is absent
- **THEN** opening fails, and `vault-check` reports a backend finding naming the missing file
- Proof: `test_obsidian__config_blocks__missing_config_refused`

### Requirement: Optional dashboards
THE SYSTEM SHALL ship four Obsidian Bases dashboards with the backend, not in vault content: current claims, needs review, changed this week and broken references. Installing them SHALL be optional: no behavior depends on them, and a vault without them opens with no finding about them.

#### Scenario: Vault without dashboards
- **WHEN** a store has no `_system/dashboards/` folder
- **THEN** it opens, and `vault-check` reports nothing about dashboards
- Proof: `test_obsidian__optional_dashboards__vault_without_dashboards`

#### Scenario: Four bases ship
- **WHEN** the conformance tests list the backend's dashboards
- **THEN** there are exactly the four, and each parses with `filters` and `views`
- Proof: `test_obsidian__optional_dashboards__four_bases_ship`

### Requirement: Sync modes
THE SYSTEM SHALL open a vault in files mode, where an outside service syncs the folder, unless `PV_MEMORY_OBSIDIAN_SYNC` selects git mode, where the server keeps the folder current with a Git remote, or encrypted mode, which does the same with a remote encrypted as the Fit plugin encrypts it. Each mode SHALL declare its own fixed capability profile. WHEN the setting names any other mode, THE SYSTEM SHALL refuse to open the store and name the modes available.

#### Scenario: Files mode by default
- **WHEN** a store opens with no sync mode set
- **THEN** it is in files mode and declares `writes: check_then_write` and `history: none`
- Proof: `test_obsidian__sync_modes__files_mode_by_default`

#### Scenario: Unknown mode refused
- **WHEN** `PV_MEMORY_OBSIDIAN_SYNC` is `dropbox`
- **THEN** opening fails, and `vault-check` reports a backend finding naming `files`, `git` and `encrypted`
- Proof: `test_obsidian__sync_modes__unknown_mode_refused`

### Requirement: Change detection
WHILE running, THE SYSTEM SHALL check each store every 2 minutes and log the lag between each change's time and the check that saw it. In git mode it SHALL fetch and fast-forward the server's clone, using commit times; it SHALL NOT merge a clone that cannot fast-forward. In files mode it SHALL compare file modification times with the previous check. It SHALL log each store it watches at start, and say when its first pass is done.

#### Scenario: Git commit logged
- **GIVEN** git mode, a temporary bare repo and a server clone
- **WHEN** a commit lands in the bare repo and the watcher runs once
- **THEN** the watcher logs one lag entry for that commit, and the clone's files show it
- Proof: `test_obsidian__change_detection__git_commit_logged`

#### Scenario: Diverged clone not merged
- **GIVEN** git mode and a server clone with a local commit the remote does not have
- **WHEN** a different commit lands in the bare repo and the watcher runs once
- **THEN** the pass fails and the clone's files are unchanged
- Proof: `test_obsidian__change_detection__diverged_clone_not_merged`

#### Scenario: Watch command once
- **GIVEN** git mode and a server clone of a temporary bare repo
- **WHEN** a commit lands in the bare repo and `pv-memory watch --once` runs on the clone
- **THEN** it logs one lag entry naming that commit and exits 0
- Proof: `test_obsidian__change_detection__watch_command_once`

#### Scenario: File change logged
- **GIVEN** files mode and a watched vault after its first, baseline check
- **WHEN** an outside service rewrites a note
- **THEN** the next check logs one lag entry naming that file
- Proof: `test_obsidian__change_detection__file_change_logged`

#### Scenario: Start announced
- **WHEN** the watcher starts on two stores
- **THEN** it logs one line per store naming it, and one line when the first pass is done
- Proof: `test_obsidian__change_detection__start_announced`

### Requirement: Encrypted mode
WHILE in encrypted mode, THE SYSTEM SHALL read the remote as the Fit plugin writes it, paths and contents encrypted with Fit's method, and decrypt it into the vault folder on each pull. It SHALL refuse to open without a non-empty password in the file `PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE` names, refuse a pull in which no path decrypts before writing anything, and skip any decrypted path that would leave the vault folder.

#### Scenario: Fit vectors decrypt
- **WHEN** a path and a file encrypted by Fit's method are decrypted with the same password
- **THEN** they match the original path and bytes, and encrypting the path again gives Fit's ciphertext
- Proof: `test_obsidian__encrypted_mode__fit_vectors_decrypt`

#### Scenario: Encrypted remote read
- **GIVEN** encrypted mode with a password and a bare clone of a remote holding Fit-encrypted notes
- **WHEN** the watcher runs, and runs again after a device pushes an edit and a deletion
- **THEN** the vault folder holds the decrypted notes, the second pass logs the new commit, the edit shows and the deleted note is gone
- Proof: `test_obsidian__encrypted_mode__encrypted_remote_read`

#### Scenario: Wrong password refused
- **WHEN** the configured password decrypts none of the remote's paths
- **THEN** the pass fails and no file is written to the vault folder
- Proof: `test_obsidian__encrypted_mode__wrong_password_refused`

#### Scenario: Unsafe path skipped
- **WHEN** a remote path decrypts to `../escape.md`
- **THEN** nothing is written outside the vault folder, and the other notes are decrypted
- Proof: `test_obsidian__encrypted_mode__unsafe_path_skipped`

#### Scenario: Password required
- **WHEN** encrypted mode is selected and the password file is unset or empty
- **THEN** opening fails, and `vault-check` reports a backend finding naming `PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE`
- Proof: `test_obsidian__encrypted_mode__password_required`

### Requirement: Template conformance
The test suite SHALL verify the shipped templates: mem-core contains 00-pinned, 10-semantic/claims, 10-semantic/entities, 20-procedural/_proposals, 30-references with one folder per domain, 40-attachments, 50-quarantine, _inbox, and _system with activity and reports; mem-episodes and mem-system templates exist; and the mem-core `.gitignore` excludes workspace files, caches, the trash and plugin data files. The runtime SHALL NOT require this layout beyond the config files.

#### Scenario: Fresh template opens cleanly
- **WHEN** `vault-check` runs on an unmodified copy of `vault-templates/mem-core`
- **THEN** it reports zero findings
- Proof: `test_obsidian__template_conformance__fresh_template_opens_cleanly`

#### Scenario: Layout present
- **WHEN** the conformance tests list `vault-templates/mem-core`
- **THEN** every folder above exists
- Proof: `test_obsidian__template_conformance__layout_present`

#### Scenario: Plugin data excluded
- **WHEN** the template `.gitignore` is read
- **THEN** it contains `.obsidian/plugins/*/data.json`
- Proof: `test_obsidian__template_conformance__plugin_data_excluded`

### Requirement: Claim naming
The test suite SHALL verify that claim files in shipped fixtures, and claim files the codec names, follow `<subject-slug>--<predicate>--<6-char id>.md` with the suffix matching the record's `id`, except in encrypted mode, where files pv-memory creates are named by record id alone. The runtime SHALL identify records by their `id` field, never by file name, so a renamed file still reads.

#### Scenario: Bad name caught
- **WHEN** the naming check runs on fixtures named `jane.md` and with a suffix that differs from the record's `id`
- **THEN** it flags both
- Proof: `test_obsidian__claim_naming__bad_name_caught`

#### Scenario: Renamed file still reads
- **WHEN** a user renames a claim file in Obsidian
- **THEN** core reads the record under its `id`, and `vault-check` reports nothing about the name
- Proof: `test_obsidian__claim_naming__renamed_file_still_reads`

#### Scenario: Encrypted mode names by id
- **WHEN** the naming check runs on a claim the codec named in encrypted mode
- **THEN** it accepts a file named by the record id alone
- Proof: `test_obsidian__claim_naming__encrypted_mode_names_by_id`

### Requirement: Encoding
THE SYSTEM SHALL encode a canonical record into Markdown with frontmatter as the codec decodes it: link fields as wikilinks, the body after the frontmatter, and claim files named `<subject-slug>--<predicate>--<6-char id>.md` in the claims folder; WHEN editing machine-owned fields of an existing file, THE SYSTEM SHALL keep its body and every other field byte for byte.

#### Scenario: Claim encoded
- **WHEN** a new claim with subject `jane-doe`, predicate `lives_in` and id `clm-01JB7T2K9Q4M2X` is encoded
- **THEN** its file is `jane-doe--lives_in--9Q4M2X.md` in the claims folder, its frontmatter has `subject: '[[jane-doe]]'`, and decoding it gives the same record
- Proof: `test_obsidian__encoding__claim_encoded`

#### Scenario: Field edit keeps the body
- **WHEN** the flusher sets `superseded_by` on a claim whose body the user wrote
- **THEN** only that frontmatter field changes, and the body and other fields are byte-identical
- Proof: `test_obsidian__encoding__field_edit_keeps_the_body`

### Requirement: Commits in git modes
WHILE in git or encrypted mode, THE SYSTEM SHALL apply each changeset as one commit carrying the changeset's message and trailers, after pulling and rebasing onto the remote, and push it; WHEN the push is rejected because the remote moved, THE SYSTEM SHALL pull, rebase and retry, and report a stale record when the rebase touches a record in the changeset.

#### Scenario: Commit with trailers pushed
- **GIVEN** git mode with a bare remote
- **WHEN** a changeset is applied
- **THEN** the remote holds one new commit whose trailers include Op-Ids, Refs, On-Behalf-Of, Client and Scope
- Proof: `test_obsidian__commits_in_git_modes__commit_with_trailers_pushed`

#### Scenario: Remote moved
- **WHEN** a device pushes an edit to another file between the flusher's pull and its push
- **THEN** the flusher rebases, pushes, and both changes are on the remote
- Proof: `test_obsidian__commits_in_git_modes__remote_moved`

### Requirement: Encrypted writes
WHILE in encrypted mode, THE SYSTEM SHALL encrypt every path and file it pushes as the Fit plugin does, so Fit on a device decrypts them, and SHALL name each file it creates by record id alone, since Fit leaves file names recoverable.

#### Scenario: Fit reads what the flusher wrote
- **WHEN** the flusher pushes a new claim in encrypted mode
- **THEN** decrypting the remote with Fit's method gives the claim's file, and its decrypted path ends in the record id with no subject or predicate in it
- Proof: `test_obsidian__encrypted_writes__fit_reads_what_the_flusher_wrote`

### Requirement: Dashboard install
WHEN `PV_MEMORY_OBSIDIAN_DASHBOARDS` is `install`, THE SYSTEM SHALL have the flusher install each shipped dashboard missing from the core store's `_system/dashboards/` as one attributed changeset, and SHALL never overwrite a dashboard file that exists, whatever its contents; WHEN the setting is unset, no dashboard is written.

#### Scenario: Missing dashboards installed when opted in
- **WHEN** the setting is `install`, the store holds one of the four dashboards edited by the user, and the flusher runs
- **THEN** the three missing dashboards are written in one changeset whose trailers include `Refs: dashboards` and `Client: pv-memory`, and the user's edited dashboard is unchanged
- Proof: `test_obsidian__dashboard_install__missing_dashboards_installed_when_opted_in`

#### Scenario: Nothing installed by default
- **WHEN** the setting is unset and the flusher runs on a store without dashboards
- **THEN** no dashboard is written and no changeset is made for them
- Proof: `test_obsidian__dashboard_install__nothing_installed_by_default`
