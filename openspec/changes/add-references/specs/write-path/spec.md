# Spec Delta: write-path

## ADDED Requirements

### Requirement: Claims cite references
WHEN a stored item cites `references` to a domain the client may cite, THE SYSTEM SHALL keep only a pointer and label for each, reusing a Reference the client can read with the same domain and external id and otherwise creating one with the domain's master as `authority`, `status: ok` and the item's label, and SHALL record the Reference ids on the item.

#### Scenario: Reference created and cited
- **GIVEN** a `calendar` domain that allows `reference`, and a client that may write `reference`
- **WHEN** the client remembers a user-stated decision citing `{domain: calendar, external_id: evt-123, label: "Acme Corp roadmap review"}`
- **THEN** a `ref-` record with that domain, external id, label, `authority` set to the master and `status: ok` is logged, and the claim and the receipt carry its id
- Proof: `test_write_path__claims_cite_references__reference_created_and_cited`

#### Scenario: Existing reference reused
- **WHEN** two claims, in one call or in two, cite the same domain and external id
- **THEN** both carry the same `ref-` id, and only one Reference exists
- Proof: `test_write_path__claims_cite_references__existing_reference_reused`

#### Scenario: Unreadable reference not reused
- **GIVEN** a Reference with that domain and external id labelled outside the client's read labels
- **WHEN** the client cites it
- **THEN** a new Reference is created with the client's label, and the existing one is not named in the receipt
- Proof: `test_write_path__claims_cite_references__unreadable_reference_not_reused`

#### Scenario: Quarantined item keeps its reference
- **WHEN** a client remembers an `email` item citing an `email` reference
- **THEN** the quarantine item carries the Reference id
- Proof: `test_write_path__claims_cite_references__quarantined_item_keeps_its_reference`

### Requirement: References allowed
IF an item cites a domain that is not among the client's domains or does not list `reference` in `memory_may_store`, or the client's `may_write` lacks `reference`, THEN THE SYSTEM SHALL refuse the item under `references_allowed`, store nothing for it, and name the domains the client may cite.

#### Scenario: Domain not allowed
- **WHEN** a client cites a `recipes` domain whose `memory_may_store` lacks `reference`
- **THEN** the item is refused under `references_allowed`, the refusal lists the domains the client may cite, and nothing is logged
- Proof: `test_write_path__references_allowed__domain_not_allowed`

#### Scenario: Another client's domain refused
- **GIVEN** `calendar-work` scoped to `claude-work`
- **WHEN** `claude` cites `calendar-work`
- **THEN** the item is refused under `references_allowed`
- Proof: `test_write_path__references_allowed__another_clients_domain_refused`

#### Scenario: Scope without reference refused
- **WHEN** a client whose `may_write` lacks `reference` cites an allowed domain
- **THEN** the item is refused under `references_allowed`, and the refusal says the scope does not allow references
- Proof: `test_write_path__references_allowed__scope_without_reference_refused`

#### Scenario: Secret in a reference refused
- **WHEN** a reference's label holds an API key
- **THEN** the item is refused under `no_secret`
- Proof: `test_write_path__references_allowed__secret_in_a_reference_refused`
