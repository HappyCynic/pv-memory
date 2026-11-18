# records Specification

## Purpose
Canonical record rules decide which records core may rely on. They check the schema stamp, config and required fields at runtime and skip and report unusable records, while tests check that shipped content conforms.

## Requirements

### Requirement: Schema stamp
WHEN a store declares a `pv_memory_schema` version the server does not support, THE SYSTEM SHALL refuse to open the store and name both versions.

#### Scenario: Newer store refused
- **GIVEN** a store declares `pv_memory_schema: 2` and the server supports only 1
- **WHEN** the store is opened
- **THEN** opening fails with a message naming versions 2 and 1, and `vault-check` exits non-zero
- Proof: `test_records__schema_stamp__newer_store_refused`

### Requirement: Config validation
WHEN the authorities, policies or scopes config does not validate against `schemas/config.schema.json`, THE SYSTEM SHALL refuse to open the store and report the config name and the failing path.

#### Scenario: Unknown write mode refused
- **WHEN** a client's scope sets `write_mode: everything`
- **THEN** opening fails, naming config `scopes` and the path to that client's `write_mode`
- Proof: `test_records__config_validation__unknown_write_mode_refused`

### Requirement: Unusable records skipped
WHEN a canonical record lacks a field that `schemas/records.schema.json` requires for its type, THE SYSTEM SHALL report the record and the missing field, and SHALL leave that record out of what core reads instead of failing the store.

#### Scenario: Missing field skipped
- **WHEN** a semantic claim omits `valid_from`
- **THEN** `vault-check` reports that record's id and location and the field `valid_from`, and reading semantic records through core does not return it
- Proof: `test_records__unusable_records_skipped__missing_field_skipped`

### Requirement: Layered findings
THE SYSTEM SHALL report every `vault-check` finding with its layer (`backend` or `records`), its location, its rule and a message, and SHALL exit non-zero when any finding is error-level.

#### Scenario: Layers distinguished
- **GIVEN** a store whose scopes config file is missing and one claim missing `valid_from`
- **WHEN** `vault-check` runs
- **THEN** the missing-config finding has layer `backend`, the missing-field finding has layer `records`, and the exit code is non-zero
- Proof: `test_records__layered_findings__layers_distinguished`

### Requirement: Shipped content conformance
The test suite SHALL verify that every record, config block and skill the project ships (vault templates, test fixtures and `skills/`) conforms to the record and config schemas: records are flat except the `metadata` mapping of procedural records, procedural records follow the Agent Skills format, and nothing matches a secret pattern. The runtime SHALL NOT re-check these rules.

#### Scenario: Templates conform
- **WHEN** the conformance tests run over `vault-templates/`
- **THEN** every config block and record validates, and no finding is reported
- Proof: `test_records__shipped_content__templates_conform`

#### Scenario: Skills conform
- **WHEN** the conformance tests read every SKILL.md in `vault-templates/` and `skills/`
- **THEN** each has a `name` of at most 64 characters, made of lowercase letters and digits joined by single hyphens with no hyphen at either end, matching its folder, and a non-empty `description` of at most 1,024 characters, as the Agent Skills specification requires
- Proof: `test_records__shipped_content__skills_conform`

#### Scenario: Bad skill name caught
- **WHEN** the skill check and the record schema run on fixture skills named `-pdf`, `pdf-`, `pdf--processing`, `PDF-Processing`, `pdf_processing`, a name with a non-ASCII letter, a 65-character name and an empty name
- **THEN** both report each one, and both pass `pdf-processing-2`
- Proof: `test_records__shipped_content__bad_skill_name_caught`

#### Scenario: Nested object caught
- **WHEN** the flatness check runs on a fixture claim with a nested mapping, and on a procedural fixture with a `metadata` mapping
- **THEN** it flags the claim's field and passes the procedural record
- Proof: `test_records__shipped_content__nested_object_caught`

#### Scenario: Secret caught
- **WHEN** the conformance secret check runs on a fixture whose statement contains `sk-` followed by 40 alphanumeric characters
- **THEN** it reports a secret finding that does not contain the key
- Proof: `test_records__shipped_content__secret_caught`

### Requirement: Approval findings
WHEN `vault-check` reads a skill marked approved, or a pin, whose `approved_rev` no longer matches its content, THE SYSTEM SHALL report an `approval_lapsed` warning that names the record and says how recall treats it; the warning SHALL NOT fail the check, and a proposed skill SHALL NOT be reported.

#### Scenario: Lapsed approvals reported
- **WHEN** `vault-check` runs on a template vault, then on one with a pin and an approved skill whose revisions do not match their content
- **THEN** the first run has no findings, the second reports one `approval_lapsed` warning for each, and the command exits 0
- Proof: `test_records__approval_findings__lapsed_approvals_reported`
