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

### Requirement: Review queue
WHEN a client asks for pending items, THE SYSTEM SHALL return up to the limit of pending items within the client's read labels, filtered by the requested kinds: conflicts first, then quarantine items soonest to expire, inferences held for ratification, pin requests, configuration proposals, records marked wrong or contradicted, and proposed skills by name, each with its kind, statement, content revision and the verdicts it allows, which are none when the client's scope does not allow verdicts.

#### Scenario: Pending items listed
- **WHEN** a store holds a pending quarantine item, a reviewed one and a proposed skill, and a client that may record verdicts asks for up to ten items
- **THEN** it gets the pending item and the proposal, each with its revision and allowed verdicts, and not the reviewed item
- Proof: `test_recall__review_queue__pending_items_listed`

#### Scenario: Verdicts follow scope
- **WHEN** a client whose scope does not allow verdicts asks for pending items
- **THEN** each item lists no allowed verdicts
- Proof: `test_recall__review_queue__verdicts_follow_scope`

#### Scenario: Write-path items listed
- **WHEN** the log holds a conflict, a held inference and a pin request
- **THEN** the review lists the conflict first, then the inference with verdict `ratify`, then the pin request, each with its revision
- Proof: `test_recall__review_queue__write_path_items_listed`

#### Scenario: Configuration proposals after pin requests
- **WHEN** the queue holds a pin request, a configuration proposal and a proposed skill
- **THEN** the review lists the pin request, then the configuration proposal with kind `config_change`, then the skill
- Proof: `test_recall__review_queue__configuration_proposals_after_pin_requests`
