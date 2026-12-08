# Spec Delta: backends/obsidian

## ADDED Requirements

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

## MODIFIED Requirements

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
