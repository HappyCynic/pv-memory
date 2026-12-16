# Spec Delta: tool-contract

## ADDED Requirements

### Requirement: Draft note tool
THE SYSTEM SHALL offer `memory_draft_note` in tools v1, taking `client`, `client_ref`, `body` and `source_kind` with optional `handle`, `about` and `sensitivity`, and its description SHALL say that a drafted note's facts are held until the user approves the note and that the note's words are not the user's; `memory_review` inbox items SHALL gain the optional fields `drafted_by`, `about`, `source_kind` and `claims`.

#### Scenario: Tool in the contract
- **WHEN** the contract is loaded
- **THEN** it lists `memory_draft_note` with those inputs, and the snapshot comparison passes with only optional additions to existing tools
- Proof: `test_tool_contract__draft_note_tool__tool_in_the_contract`

#### Scenario: Repeated client_ref returns the first receipt
- **WHEN** a client drafts twice with the same `client_ref`
- **THEN** the second call returns the first receipt and files nothing new
- Proof: `test_tool_contract__draft_note_tool__repeated_client_ref_returns_first_receipt`
