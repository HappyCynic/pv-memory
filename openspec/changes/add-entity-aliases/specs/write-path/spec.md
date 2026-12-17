# Spec Delta: write-path

## ADDED Requirements

### Requirement: Alias match
WHEN a claim's normalized subject is an alias of an entity record, THE SYSTEM SHALL attach the claim to that entity without calling a model.

#### Scenario: Alias attaches the claim
- **GIVEN** an entity note `john-doe` with alias "Jon Doe"
- **WHEN** a client remembers a claim about "Jon Doe"
- **THEN** the claim's subject is `john-doe` and no alias proposal is filed
- Proof: `test_write_path__alias_match__alias_attaches_the_claim`

### Requirement: Near-miss proposes, never merges
WHEN a canonicalizer chooses an existing entity that neither the normalized subject nor any of its aliases matches, THE SYSTEM SHALL store the claim under its own normalized subject and file an alias proposal for the pair, unless one is already pending or was rejected.

#### Scenario: Near-miss stored apart and asked
- **GIVEN** claims about `john-doe`, and a canonicalizer that maps "Jon Doe" to `john-doe`
- **WHEN** a client remembers a claim about "Jon Doe"
- **THEN** the claim's subject is `jon-doe`, an alias proposal for (`jon-doe`, `john-doe`) is pending, and the receipt says the user will be asked
- Proof: `test_write_path__near_miss_proposes__near_miss_stored_apart_and_asked`

#### Scenario: Rejected pair not asked again
- **GIVEN** the user rejected (`jon-doe`, `john-doe`)
- **WHEN** another claim about "Jon Doe" maps to `john-doe`
- **THEN** it is stored under `jon-doe` and no proposal is filed; nor is a second one filed while one is pending
- Proof: `test_write_path__near_miss_proposes__rejected_pair_not_asked_again`

### Requirement: Alias verdict
WHEN the user approves an alias proposal, THE SYSTEM SHALL add the alias to the entity's note, creating it if missing, close each one-value claim the combined set's latest claim supersedes with `superseded_by` and `valid_to`, and mark the newer of two claims with the same predicate and value `merged_into` the older; WHEN the user rejects it, THE SYSTEM SHALL change no claim.

#### Scenario: Approval combines currency
- **GIVEN** `john-doe works_at Acme Corp` (valid 2026-01-01) and `jon-doe works_at Fabrikam` (valid 2026-06-01), and an alias proposal for the pair
- **WHEN** the user approves it
- **THEN** the entity note `john-doe` lists the alias, the Acme Corp claim is closed by the Fabrikam claim, and recall of where John Doe works returns Fabrikam only
- Proof: `test_write_path__alias_verdict__approval_combines_currency`

#### Scenario: Duplicate marked merged
- **WHEN** both names carry `prefers_drink tea` and the alias is approved
- **THEN** the newer claim is `merged_into` the older, and recall returns one of them
- Proof: `test_write_path__alias_verdict__duplicate_marked_merged`

#### Scenario: Many-value facts kept
- **WHEN** both names carry different `likes` values (cardinality many) and the alias is approved
- **THEN** both claims stay current
- Proof: `test_write_path__alias_verdict__many_value_facts_kept`

#### Scenario: Rejection keeps them apart
- **WHEN** the user rejects the proposal
- **THEN** no claim and no entity note changes, and the proposal is marked rejected
- Proof: `test_write_path__alias_verdict__rejection_keeps_them_apart`
