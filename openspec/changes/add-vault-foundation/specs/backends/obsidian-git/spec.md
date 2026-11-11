# Delta for backends/obsidian-git

## ADDED Requirements

### Requirement: Codec
THE SYSTEM SHALL decode each Markdown record into a canonical record: frontmatter fields become fields, a wikilink in a link field becomes the linked record id, and the text after the frontmatter becomes the body.

#### Scenario: Wikilink subject decoded
- **WHEN** a claim's frontmatter has `subject: '[[jane-doe]]'`
- **THEN** the decoded record has `subject: jane-doe`
- Proof: `test_obsidian_git__codec__wikilink_subject_decoded`

#### Scenario: Aliased wikilink decoded
- **WHEN** a claim's frontmatter has `subject: '[[jane-doe|Jane]]'`
- **THEN** the decoded record has `subject: jane-doe`
- Proof: `test_obsidian_git__codec__aliased_wikilink_decoded`

#### Scenario: Body preserved
- **WHEN** a claim has notes the user wrote below the frontmatter
- **THEN** the decoded record's `body` holds that text unchanged
- Proof: `test_obsidian_git__codec__body_preserved`

### Requirement: Config blocks
THE SYSTEM SHALL read the authorities, policies and scopes config from the first fenced `yaml` block of `_system/authorities.md`, `_system/policies.md` and `_system/scopes.md`, and the schema stamp from the frontmatter of `_system/policies.md`. WHEN one of these files is missing, THE SYSTEM SHALL refuse to open the store and name the file.

#### Scenario: Missing config refused
- **WHEN** `_system/scopes.md` is absent
- **THEN** opening fails, and `vault-check` reports a backend finding naming the missing file
- Proof: `test_obsidian_git__config_blocks__missing_config_refused`

### Requirement: Optional dashboards
THE SYSTEM SHALL ship four Obsidian Bases dashboards with the backend, not in vault content: current claims, needs review, changed this week and broken references. Installing them SHALL be optional: no behavior depends on them, and a vault without them opens with no finding about them.

#### Scenario: Vault without dashboards
- **WHEN** a store has no `_system/dashboards/` folder
- **THEN** it opens, and `vault-check` reports nothing about dashboards
- Proof: `test_obsidian_git__optional_dashboards__vault_without_dashboards`

#### Scenario: Four bases ship
- **WHEN** the conformance tests list the backend's dashboards
- **THEN** there are exactly the four, and each parses with `filters` and `views`
- Proof: `test_obsidian_git__optional_dashboards__four_bases_ship`

### Requirement: Server clone sync
WHILE running, THE SYSTEM SHALL fetch each store's repo every 2 minutes and log the lag between a new commit's timestamp and the fetch that saw it.

#### Scenario: Lag logged
- **GIVEN** a temporary bare repo and a clone
- **WHEN** a commit lands in the bare repo and the watcher runs once
- **THEN** the watcher logs one lag entry for that commit
- Proof: `test_obsidian_git__server_clone_sync__lag_logged`

### Requirement: Template conformance
The test suite SHALL verify the shipped templates: mem-core contains 00-pinned, 10-semantic/claims, 10-semantic/entities, 20-procedural/_proposals, 30-references with one folder per domain, 40-attachments, 50-quarantine, _inbox, and _system with activity and reports; mem-episodes and mem-system templates exist; and the mem-core `.gitignore` excludes workspace files, caches, the trash and plugin data files. The runtime SHALL NOT require this layout beyond the config files.

#### Scenario: Fresh template opens cleanly
- **WHEN** `vault-check` runs on an unmodified copy of `vault-templates/mem-core`
- **THEN** it reports zero findings
- Proof: `test_obsidian_git__template_conformance__fresh_template_opens_cleanly`

#### Scenario: Layout present
- **WHEN** the conformance tests list `vault-templates/mem-core`
- **THEN** every folder above exists
- Proof: `test_obsidian_git__template_conformance__layout_present`

#### Scenario: Plugin data excluded
- **WHEN** the template `.gitignore` is read
- **THEN** it contains `.obsidian/plugins/*/data.json`
- Proof: `test_obsidian_git__template_conformance__plugin_data_excluded`

### Requirement: Claim naming
The test suite SHALL verify that claim files in shipped fixtures, and claim files the codec names once encoding exists, follow `<subject-slug>--<predicate>--<6-char id>.md` with the suffix matching the record's `id`. The runtime SHALL identify records by their `id` field, never by file name, so a renamed file still reads.

#### Scenario: Bad name caught
- **WHEN** the naming check runs on fixtures named `jane.md` and with a suffix that differs from the record's `id`
- **THEN** it flags both
- Proof: `test_obsidian_git__claim_naming__bad_name_caught`

#### Scenario: Renamed file still reads
- **WHEN** a user renames a claim file in Obsidian
- **THEN** core reads the record under its `id`, and `vault-check` reports nothing about the name
- Proof: `test_obsidian_git__claim_naming__renamed_file_still_reads`
