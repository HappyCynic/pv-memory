# Spec Delta: configuration

## ADDED Requirements

### Requirement: Relabel statement per operation
WHEN a proposal holds several relabel operations, THE SYSTEM SHALL list under each operation only the records that operation moves.

#### Scenario: Two relabels into one label
- **WHEN** a proposal relabels two records from `personal` to `soccer` and one from `family` to `soccer`
- **THEN** the statement says 2 records from personal and 1 from family, each with its own ids, and approving moves all three
- Proof: `test_configuration__relabel_statement_per_operation__two_relabels_into_one_label`

### Requirement: Unknown keys show a valid path
WHEN a configuration change names a key that does not exist, THE SYSTEM SHALL include in the refusal a corrected path when one can be found, else an example key for that configuration.

#### Scenario: Missing map level suggested
- **WHEN** a change sets `authorities/x/master` or `authority/authorities/x/master`
- **THEN** the refusal suggests `authorities/domains/x/master`
- Proof: `test_configuration__unknown_keys_show_a_valid_path__missing_map_level_suggested`

#### Scenario: Example key otherwise
- **WHEN** a change sets `policies/nonsense`
- **THEN** the refusal includes the example key `policies/recall/budget_tokens`
- Proof: `test_configuration__unknown_keys_show_a_valid_path__example_key_otherwise`
