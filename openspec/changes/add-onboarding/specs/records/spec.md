# Spec Delta: records

## ADDED Requirements

### Requirement: Deployment label list
THE SYSTEM SHALL take the sensitivity labels a store may use from the deployment's label list, which names each label, describes it for the user, and marks one label as the default for unlabelled records; WHEN a client's read labels or the default name a label the list does not define, THE SYSTEM SHALL refuse to open the store with `config_invalid`, naming the path.

#### Scenario: Template list loads
- **WHEN** a store created from the template is opened
- **THEN** its label list has `general`, `personal`, `family`, `health`, `finance` and `work`, each with a description, and `personal` is the default
- Proof: `test_records__deployment_label_list__template_list_loads`

#### Scenario: Deployment adds a label
- **GIVEN** a label list that adds `kids`, and a claim labelled `kids`
- **WHEN** the store is opened and `vault-check` runs
- **THEN** the store opens, and the claim passes the record schema
- Proof: `test_records__deployment_label_list__deployment_adds_a_label`

#### Scenario: Undefined read label refused
- **WHEN** a client's `read_labels` names `legal` and the label list does not define it
- **THEN** opening fails with `config_invalid` at that client's `read_labels` path
- Proof: `test_records__deployment_label_list__undefined_read_label_refused`

### Requirement: Undefined record labels skipped
WHEN a record carries a sensitivity label the deployment's label list does not define, THE SYSTEM SHALL treat it as an unusable record: it SHALL leave the record out of what core reads, and `vault-check` SHALL report a `label_undefined` error naming the record and the label and saying to correct the label or define it.

#### Scenario: Unknown label skipped
- **GIVEN** a claim labelled `famly`, which the label list does not define
- **WHEN** `vault-check` runs and core reads semantic records
- **THEN** `vault-check` reports `label_undefined` for that claim as an error and exits non-zero, and core does not return the claim
- Proof: `test_records__undefined_record_labels_skipped__unknown_label_skipped`

### Requirement: Client default label
WHERE a client's scope sets `default_label`, THE SYSTEM SHALL give that label to anything the client writes without a label, instead of the deployment's default; WHEN a client's `default_label` is not a defined label, or not one of that client's read labels, THE SYSTEM SHALL treat the scopes config as invalid, naming the path.

#### Scenario: Work-only client writes work
- **GIVEN** a client that reads `general` and `work`, with `default_label: work`
- **WHEN** it remembers a claim without a label
- **THEN** the claim is labelled `work`, and the client can recall it
- Proof: `test_records__client_default_label__work_only_client_writes_work`

#### Scenario: Unreadable default refused
- **WHEN** a client's `default_label` is `personal` but its read labels are `general` and `work`
- **THEN** the scopes config is invalid at that client's `default_label` path
- Proof: `test_records__client_default_label__unreadable_default_refused`
