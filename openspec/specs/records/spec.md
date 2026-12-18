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

### Requirement: Reference citations
THE SYSTEM SHALL allow an optional `references` list of `ref-` ids on semantic, quarantine, pin request and inbox note records, and SHALL write a Reference file under its domain's folder in the core store, or under the references folder named by id alone when the domain is not a plain slug or the store is encrypted.

#### Scenario: Cited references validate
- **WHEN** a claim with `references: [ref-…]` and the Reference it cites are checked against the records schema
- **THEN** both validate
- Proof: `test_records__reference_citations__cited_references_validate`

#### Scenario: Reference filed under its domain
- **WHEN** a Reference for `calendar` is written in files mode, and another in encrypted mode
- **THEN** the first is at `30-references/calendar/<id>.md` and the second at `30-references/<id>.md`
- Proof: `test_records__reference_citations__reference_filed_under_its_domain`

### Requirement: Entity and alias proposal records
THE SYSTEM SHALL read each note under the entities folder as an `entity` record whose id is its slug, with `kind`, `name` and `aliases`, and SHALL store alias proposals as `alias_proposal` records with the alias, the entity, a review status and a label.

#### Scenario: Hub note read as an entity
- **WHEN** the vault holds `10-semantic/entities/people/john-doe.md` with `aliases: [Jon Doe, J. Doe]`
- **THEN** it reads as an entity `john-doe` of kind `people` whose aliases normalize to `jon-doe` and `j-doe`, and it validates against the records schema
- Proof: `test_records__entity_and_alias_proposal_records__hub_note_read_as_an_entity`

#### Scenario: Alias proposal validates
- **WHEN** an alias proposal record is checked against the records schema
- **THEN** it validates, and one without `entity` does not
- Proof: `test_records__entity_and_alias_proposal_records__alias_proposal_validates`
