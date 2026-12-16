# Spec Delta: records

## ADDED Requirements

### Requirement: Inbox and claim lineage fields
THE SYSTEM SHALL accept on an inbox note the optional user-owned fields `drafted_by`, `about` and `source_kind` and a pinned `id`; on a semantic claim, `evidence` items that are episode ids or inbox note ids, and the optional `note_quote`; and `inbox_draft` among the kinds in a client scope's `may_write`.

#### Scenario: Drafted note and lineage conform
- **WHEN** `vault-check` reads a drafted inbox note with a pinned id, and a claim whose evidence names that note and which carries `note_quote`
- **THEN** it reports no findings for either
- Proof: `test_records__inbox_and_claim_lineage_fields__drafted_note_and_lineage_conform`

#### Scenario: Duplicate pinned id reported
- **WHEN** two inbox notes carry the same pinned id
- **THEN** `vault-check` reports a duplicate id
- Proof: `test_records__inbox_and_claim_lineage_fields__duplicate_pinned_id_reported`
