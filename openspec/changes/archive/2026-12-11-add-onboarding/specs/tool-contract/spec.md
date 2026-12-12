# Spec Delta: tool-contract

## ADDED Requirements

### Requirement: Configuration tools
THE SYSTEM SHALL add two tools to tools v1 without changing any existing tool's inputs: `memory_config`, read-only, taking a `handle`; and `memory_configure`, a write, taking a `handle`, the change and the user's quote. Their descriptions SHALL say that a proposal is applied only after the user approves it through `memory_review`, and that approval is never inferred from conversation.

#### Scenario: Tools added
- **WHEN** the contract file is loaded
- **THEN** it lists fifteen tools, `memory_config` has `readOnlyHint: true`, `memory_configure` has `readOnlyHint: false`, both require `handle`, and the snapshot comparison still passes for the thirteen existing tools
- Proof: `test_tool_contract__configuration_tools__tools_added`

#### Scenario: Descriptions carry the approval rule
- **WHEN** the descriptions of `memory_config` and `memory_configure` are read
- **THEN** `memory_configure`'s names `memory_review` and says it never applies a change by itself
- Proof: `test_tool_contract__configuration_tools__descriptions_carry_the_approval_rule`

### Requirement: Configuration review items
WHEN `memory_review` lists a `config_change` item, THE SYSTEM SHALL return it with its revision, a plain-language statement of the change, the user's quote, `affects_proposer`, and the verdicts `approve`, `change` (approve a revised change, given as operations in the verdict's `change` field), `reject` and `skip`, as optional fields of the existing result; `memory_review`'s `kinds` input SHALL accept `config_change` as one more value, which keeps v1 compatible because it only accepts more.

#### Scenario: Config change in review
- **GIVEN** a pending proposal to add label `kids`
- **WHEN** a client that may record verdicts calls `memory_review`
- **THEN** the item has kind `config_change`, a revision, a statement naming `kids`, the user's quote and the four verdicts
- Proof: `test_tool_contract__configuration_review_items__config_change_in_review`
