# Spec Delta: tool-contract

## ADDED Requirements

### Requirement: Supersede statement input
`memory_supersede` SHALL accept an optional `statement`, a non-empty string; this is an optional addition, so tools v1 stays compatible.

#### Scenario: Contract accepts the statement
- **WHEN** the contract is loaded
- **THEN** a supersede call with `statement` validates, one with an empty statement does not, and the snapshot comparison passes with only optional additions
- Proof: `test_tool_contract__supersede_statement_input__contract_accepts_the_statement`
