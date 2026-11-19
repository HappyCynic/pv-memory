# Spec Delta: recall

## MODIFIED Requirements

### Requirement: Quarantine and scope exclusion
THE SYSTEM SHALL never return quarantined items, suppressed items or items whose sensitivity label is not in the calling client's read labels. An item with no label reads as the deployment's default label; an item whose label the deployment does not define is an unusable record and is never read.

#### Scenario: Muse cannot read family items
- **WHEN** a client with Muse's scope recalls a family-labelled claim
- **THEN** it is absent from results
- Proof: `test_recall__scope_exclusion__muse_cannot_read_family`

#### Scenario: Undefined label unreadable
- **GIVEN** a claim labelled `legal`, a label the deployment does not define, and a client whose read labels include every defined label
- **WHEN** the client recalls it, searches for it or gets it by id
- **THEN** it is absent from recall and search, and `memory_get` answers as for a missing record
- Proof: `test_recall__quarantine_and_scope_exclusion__undefined_label_unreadable`

#### Scenario: Unlabelled item uses the default
- **GIVEN** a deployment whose default label is `family` and an unlabelled claim
- **WHEN** a client that reads `family` but not `personal` recalls it
- **THEN** it is returned
- Proof: `test_recall__quarantine_and_scope_exclusion__unlabelled_item_uses_the_default`
