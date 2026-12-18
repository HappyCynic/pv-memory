# access-journal Specification

## Purpose

The access journal records every retrieval and use signal that recall ranks by. It is copied to mem-system at each flush and rebuilt from there, so a server on a disposable host keeps its ranking history.

## Requirements

### Requirement: Journal copied to mem-system
THE SYSTEM SHALL copy each access event to `journal/<day>.jsonl` and each feedback note to `journal/notes/<day>.jsonl` in mem-system at the next flush, each exactly once.

#### Scenario: Notes drained beside events
- **WHEN** a client marks a claim wrong with a note and the flusher runs twice
- **THEN** the note is in that day's notes file once, and the events are in that day's events file once
- Proof: `test_access_journal__journal_copied__notes_drained_beside_events`

### Requirement: Journal rebuilt from mem-system
WHEN the scheduler starts and mem-system holds more journal lines than the journal knows it drained, or when the user runs `pv-memory journal-rebuild`, THE SYSTEM SHALL rebuild the journal from mem-system's lines, keep every event and note not yet drained, never drain a restored line again, and give the same activation and tiers as the journal it replaces.

#### Scenario: Lost journal rebuilt
- **GIVEN** a journal whose events and notes were drained to mem-system
- **WHEN** `journal.sqlite` is deleted and the scheduler starts
- **THEN** each record's use and distrust times and notes equal the old journal's, and recall ranks the same
- Proof: `test_access_journal__rebuilt__lost_journal_rebuilt`

#### Scenario: Undrained events kept
- **GIVEN** a new journal in which the server has recorded uses before the scheduler starts
- **WHEN** the rebuild runs and then the flusher
- **THEN** those uses are kept and drained once, and no restored line is drained again
- Proof: `test_access_journal__rebuilt__undrained_events_kept`

#### Scenario: Current journal left alone
- **WHEN** the scheduler starts with a journal that is not behind mem-system
- **THEN** no rebuild runs
- Proof: `test_access_journal__rebuilt__current_journal_left_alone`

### Requirement: mem-system cloned from its backup
WHEN mem-system is missing and `PV_MEMORY_SYSTEM_REPO` names a remote, THE SYSTEM SHALL clone the remote, and SHALL start an empty repository with that remote only when the clone fails, logging why.

#### Scenario: Missing store cloned
- **GIVEN** a backup remote holding a drained journal
- **WHEN** mem-system's folder is deleted and the scheduler starts
- **THEN** the folder is a clone of the remote, and the journal is rebuilt from it
- Proof: `test_access_journal__cloned__missing_store_cloned`
