# Spec Delta: recall

## ADDED Requirements

### Requirement: Reference labels in review
WHEN an inbox note cites references, THE SYSTEM SHALL list each in the note's review item with its id, domain and label, or with its id and `found: false` when it is missing or outside the client's read labels, and SHALL NOT include its external id.

#### Scenario: Drafted note lists what it cites
- **WHEN** a note drafted with one calendar reference is listed by `memory_review`
- **THEN** the item's `references` holds that reference's id, domain and label, and no external id
- Proof: `test_recall__reference_labels_in_review__drafted_note_lists_what_it_cites`

### Requirement: Reference table in responses
WHEN recall, search or context returns items that cite references, THE SYSTEM SHALL return one `references` map from each cited id to its domain and label, each id once, with `found: false` and no label for a reference that is missing or outside the client's read labels, SHALL count the map against the token budget where there is one, and SHALL NOT include any external id.

#### Scenario: Each reference listed once
- **WHEN** recall returns three claims recorded from one meeting note
- **THEN** the response's `references` holds the meeting's reference once, with its domain and label, and each claim keeps the id
- Proof: `test_recall__reference_table_in_responses__each_reference_listed_once`

#### Scenario: External id never returned
- **WHEN** recall, search and context return claims that cite a reference
- **THEN** none of the responses holds its external id
- Proof: `test_recall__reference_table_in_responses__external_id_never_returned`

#### Scenario: Unreadable reference has no label
- **WHEN** a returned claim cites a reference outside the client's read labels
- **THEN** its entry is `found: false` with no domain or label
- Proof: `test_recall__reference_table_in_responses__unreadable_reference_has_no_label`

#### Scenario: Table counts against the budget
- **WHEN** recall's budget fits a claim but not the claim and its reference's entry
- **THEN** the claim is left out and counted in `left_out`
- Proof: `test_recall__reference_table_in_responses__table_counts_against_the_budget`
