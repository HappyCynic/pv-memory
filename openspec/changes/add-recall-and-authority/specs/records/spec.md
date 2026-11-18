# Delta for records

## MODIFIED Requirements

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
