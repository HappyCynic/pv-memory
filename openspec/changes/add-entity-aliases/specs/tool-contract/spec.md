# Spec Delta: tool-contract

## ADDED Requirements

### Requirement: Alias review kind
`memory_review`'s `kinds` input SHALL accept `alias` as one more value, which keeps tools v1 compatible because it only accepts more.

#### Scenario: Contract accepts the alias kind
- **WHEN** the contract is loaded
- **THEN** `kinds: ["alias"]` validates and the snapshot comparison passes with only additions
- Proof: `test_tool_contract__alias_review_kind__contract_accepts_the_alias_kind`
