# Delta for index

## Purpose
The search index is a rebuildable cache of canonical records read through the storage port. It is kept current from each store's change feed, holds no record that fails the required fields or contains a secret, and can be deleted and rebuilt at any time.

## ADDED Requirements

### Requirement: Rebuildable
THE SYSTEM SHALL build the index only from canonical records read through the storage port, so a full rebuild from the store reproduces the index that incremental updates produced.

#### Scenario: Rebuild matches incremental
- **GIVEN** an index kept current by incremental updates from the change feed
- **WHEN** the index is dropped and rebuilt from the store
- **THEN** both hold the same records, revisions, validity windows and edges
- Proof: `test_index__rebuildable__rebuild_matches_incremental`

### Requirement: Change feed indexing
WHILE running, THE SYSTEM SHALL read each store's change feed every 2 minutes and index the edits it reports as user-authored changes.

#### Scenario: User edit indexed
- **WHEN** the user edits a claim's body outside pv-memory and the watcher runs once
- **THEN** the index holds the new revision and marks the change as user-authored
- Proof: `test_index__change_feed_indexing__user_edit_indexed`

### Requirement: Secrets never indexed
WHEN a record in a store contains a string matching a secret pattern, THE SYSTEM SHALL leave it out of the index and report it without echoing the value.

#### Scenario: Key in a user edit
- **WHEN** the user edits a claim to include `sk-` followed by 40 alphanumeric characters and the watcher indexes the change
- **THEN** the index holds no entry for that claim, and the finding names the record but not the key
- Proof: `test_index__secrets_never_indexed__key_in_a_user_edit`
