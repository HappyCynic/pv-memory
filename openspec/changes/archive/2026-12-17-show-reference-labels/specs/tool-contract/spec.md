# Spec Delta: tool-contract

## ADDED Requirements

### Requirement: Reference fields described
The descriptions of `memory_recall`, `memory_search`, `memory_context` and `memory_review` SHALL say that cited references' labels are returned in `references`.

#### Scenario: Descriptions name references
- **WHEN** the contract is loaded
- **THEN** each of those four descriptions mentions `references`
- Proof: `test_tool_contract__reference_fields_described__descriptions_name_references`
