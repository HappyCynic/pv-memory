# Spec Delta: tool-contract

## ADDED Requirements

### Requirement: Reference inputs
THE SYSTEM SHALL accept an optional `references` array, of at most 10 items of `{domain, external_id, label}`, on each `memory_remember` claim and on `memory_draft_note`, and SHALL accept `references` as one more value of `memory_get`'s `include`; these are optional additions, so tools v1 stays compatible.

#### Scenario: Contract accepts references
- **WHEN** the contract is loaded
- **THEN** a claim and a draft with `references` validate, an item missing `external_id` does not, `include: ["references"]` validates, and the snapshot comparison passes with only optional additions
- Proof: `test_tool_contract__reference_inputs__contract_accepts_references`
