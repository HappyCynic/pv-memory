# Spec Delta: conflicts

## Purpose
Conflicts are settled by the user, never by a merge rule. At flush time core compares each record's base, pending and current values field by field; edits to different fields merge, and edits to the same field wait for the user's verdict.

## ADDED Requirements

### Requirement: Field-by-field comparison
WHEN the flusher applies an operation to a record that changed in the store since the operation's base revision, THE SYSTEM SHALL compare base, pending and current values field by field in core, the same way on every backend; WHEN the two sides changed different fields, THE SYSTEM SHALL apply the operation on top of the current record; WHEN both sides changed the same field to different values, THE SYSTEM SHALL not apply the operation.

#### Scenario: Different fields merge
- **GIVEN** a pending operation that sets a claim's `superseded_by`
- **WHEN** the user has meanwhile edited the claim's notes in the body
- **THEN** the flush applies the operation, and the record keeps the user's notes
- Proof: `test_conflicts__field_by_field_comparison__different_fields_merge`

#### Scenario: Same field held
- **GIVEN** a pending operation that changes a pin request's statement
- **WHEN** the user has meanwhile edited the same statement differently
- **THEN** the flush leaves the operation in the log, writes nothing to that record, and files a conflict
- Proof: `test_conflicts__field_by_field_comparison__same_field_held`

#### Scenario: Same value is no conflict
- **WHEN** both sides changed the same field to the same value
- **THEN** the operation is applied and no conflict is filed
- Proof: `test_conflicts__field_by_field_comparison__same_value_is_no_conflict`

### Requirement: Conflict review
WHEN a conflict is filed, THE SYSTEM SHALL list it in `memory_review` with the record, the field and its base, user and pending values, settled by `reject` (keep the user's edit), `approve` (apply the pending value) or `change` (apply the user's value); WHEN a verdict settles it, THE SYSTEM SHALL apply the chosen value at the next flush; until then, THE SYSTEM SHALL keep the record as the user left it.

#### Scenario: Conflict settled by the user
- **GIVEN** a filed conflict on a pin request's statement
- **WHEN** the user records `reject` with the revision shown
- **THEN** the held operation is dropped, the statement stays as the user wrote it, and the conflict leaves the review queue
- Proof: `test_conflicts__conflict_review__conflict_settled_by_the_user`

#### Scenario: Conflict verdicts are the contract's
- **WHEN** `memory_review` lists a conflict to a client that may record verdicts
- **THEN** its verdicts are `approve`, `reject`, `change` and `skip`, all in the tools v1 verdict list (decided 2026-12-07)
- Proof: `test_conflicts__conflict_review__conflict_verdicts_are_the_contracts`

#### Scenario: Never auto-resolved
- **WHEN** a conflict stays unsettled across ten flushes
- **THEN** the record is unchanged, the operation is still held, and the conflict is still listed
- Proof: `test_conflicts__conflict_review__never_auto_resolved`

### Requirement: Lost writes caught
WHEN a backend's `writes` capability is `check_then_write`, THE SYSTEM SHALL re-read each record it wrote after the write and, WHEN the record does not hold what was written, file a conflict instead of reporting the operation committed.

#### Scenario: Overwritten by sync
- **GIVEN** an obsidian store in files mode
- **WHEN** the sync service overwrites a file the flusher just wrote
- **THEN** the verification read reports the lost write, the operation is not marked committed, and a conflict is filed
- Proof: `test_conflicts__lost_writes_caught__overwritten_by_sync`
