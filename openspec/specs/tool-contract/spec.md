# tool-contract Specification

## Purpose
The tools v1 contract is the MCP surface every client sees: thirteen tools with input schemas, usage rules and annotations, frozen at v1 and changed only additively. It covers recall result fields, exhaustive search, handles for scoped reads, server instructions, a backend-neutral surface and attachment metadata without bytes.

## Requirements

### Requirement: Complete v1 contract
THE SYSTEM SHALL publish thirteen tools in `schemas/tools.v1.json`, each with an input schema, a description that carries its usage rule, and annotations, and SHALL serve each tool with exactly the contract's title, description and input schema.

#### Scenario: Contract shape
- **WHEN** the contract file is loaded
- **THEN** it lists exactly the thirteen `memory_*` tools, read tools have `readOnlyHint: true`, `memory_forget` has `destructiveHint: true`, and the server lists each tool with the contract's input schema unchanged, behind a function taking the same fields
- Proof: `test_tool_contract__complete_v1__contract_shape`

### Requirement: Exhaustive search tool
THE SYSTEM SHALL publish `memory_search`, a read-only tool over core's exhaustive search (ADR-017) that returns every current match over the answer threshold, with no token budget, candidate limit or decay, under the same read filters as `memory_recall`; its description SHALL warn that it can be slow and say when to use it.

#### Scenario: Search tool described
- **WHEN** the contract file is loaded
- **THEN** `memory_search` has `readOnlyHint: true`, takes `query`, `types` and `handle` but not `budget_tokens`, and its description says it can be slow and names `overflow_hint`
- Proof: `test_tool_contract__exhaustive_search__search_tool_described`

#### Scenario: Finds what recall left out
- **WHEN** a client calls `memory_recall` with a budget too small for every match, then `memory_search` with the same query
- **THEN** `memory_search` returns every item `memory_recall` returned and as many more as it counted in `left_out`
- Proof: `test_tool_contract__exhaustive_search__finds_what_recall_left_out`

### Requirement: Recall result fields
THE SYSTEM SHALL return core's results unchanged from `memory_recall` and `memory_context`, including the optional `overflow_hint` and a pin's `approval: "lapsed"`, with `abstained` true only when nothing clears the answer threshold, and both tools' descriptions SHALL say what those optional fields mean.

#### Scenario: Optional fields pass through
- **WHEN** a client calls `memory_recall` over a store whose only match is larger than the budget, and `memory_context` over a store with a pin edited since approval
- **THEN** the first result has no items, `abstained: false`, `left_out: 1` and an `overflow_hint` (present only because something was left out); the second's pin carries `approval: "lapsed"`
- Proof: `test_tool_contract__recall_results__optional_fields_pass_through`

#### Scenario: Descriptions explain them
- **WHEN** the contract file is loaded
- **THEN** the `memory_recall` description names `overflow_hint` and `memory_search`, and both it and the `memory_context` description name `approval: lapsed`
- Proof: `test_tool_contract__recall_results__descriptions_explain_fields`

### Requirement: Handle for scoped reads
WHEN `memory_recall`, `memory_search`, `memory_get`, `memory_why` or `memory_review` is called without a handle that `memory_context` issued, THE SYSTEM SHALL refuse with an agent-readable refusal that names `memory_context`, since the handle is how a Phase 1 server knows the client's read scope.

#### Scenario: Recall without handle refused
- **WHEN** a client calls `memory_recall` with no handle, and then with a handle this server never issued
- **THEN** both are refused with rules `handle_required` and `unknown_handle`, each naming `memory_context`, and a call with a handle from `memory_context` succeeds
- Proof: `test_tool_contract__handle_for_scoped_reads__recall_without_handle_refused`

#### Scenario: Review takes a handle
- **WHEN** the contract file is loaded
- **THEN** `memory_get` and `memory_review` accept an optional `handle`, like the other scoped read tools
- Proof: `test_tool_contract__handle_for_scoped_reads__review_takes_a_handle`

#### Scenario: Feedback and verdict take a handle
- **WHEN** the contract file is loaded
- **THEN** `memory_feedback` and `memory_verdict` accept an optional `handle`, so a later phase can tie a signal or a verdict to the session that made it without a breaking change
- Proof: `test_tool_contract__handle_for_scoped_reads__feedback_and_verdict_take_a_handle`

### Requirement: Additive-only evolution
Within v1, THE SYSTEM SHALL only add optional fields; removing or renaming a field, or making one required, fails the contract test.

#### Scenario: Required field added
- **WHEN** a change makes an existing optional field required
- **THEN** the snapshot comparison fails
- Proof: `test_tool_contract__additive_only__required_field_added_fails`

### Requirement: Server instructions
THE SYSTEM SHALL publish the five-line memory protocol from the contract as server instructions, name no deployment's servers in it, and repeat each tool's rule in its description.

#### Scenario: Instructions present
- **WHEN** a client initializes
- **THEN** the server instructions equal the contract's `instructions` text, which names the system of record and `user_quote`
- Proof: `test_tool_contract__server_instructions__instructions_present`

### Requirement: Backend-neutral surface
THE SYSTEM SHALL expose no file path, page id or other backend identifier in any tool's input or output schema, so the contract is identical whichever backend serves it.

#### Scenario: No backend identifiers
- **WHEN** the contract's schemas are scanned
- **THEN** no property is named `path`, `file`, `page_id` or `block_id`, and every client name (`client` and `suppress_for`'s items) and sensitivity label accepts any configured name rather than a fixed list
- Proof: `test_tool_contract__backend_neutral_surface__no_backend_identifiers`

### Requirement: Attachment metadata only
WHEN a read tool returns a record that cites attachments, THE SYSTEM SHALL return each attachment's id, name, media type, size, digest and extraction status, and SHALL never return file bytes, upload targets or download URLs in model-visible fields.

#### Scenario: Get with attachments
- **WHEN** a client calls `memory_get` with `include: [attachments]` on a claim citing one attachment
- **THEN** the result lists that attachment's metadata, and no field holds bytes or a URL
- Proof: `test_tool_contract__attachment_metadata_only__get_with_attachments`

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

### Requirement: Inbox review items
WHEN `memory_review` lists an `inbox` item, THE SYSTEM SHALL return it with its id, the note's text as the statement, the note's revision and the verdicts `approve`, `reject` and `skip`, as fields of the existing result; `memory_review`'s `kinds` input SHALL accept `inbox` as one more value, which keeps v1 compatible because it only accepts more.

#### Scenario: Inbox note in review
- **GIVEN** a pending inbox note "Jane Doe prefers tea"
- **WHEN** a client that may record verdicts calls `memory_review` with `kinds: ["inbox"]`
- **THEN** the item has kind `inbox`, the note's id and revision, that text as its statement and the three verdicts, and the call validates against the frozen contract plus the added enum value
- Proof: `test_tool_contract__inbox_review_items__inbox_note_in_review`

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

### Requirement: Supersede statement input
`memory_supersede` SHALL accept an optional `statement`, a non-empty string; this is an optional addition, so tools v1 stays compatible.

#### Scenario: Contract accepts the statement
- **WHEN** the contract is loaded
- **THEN** a supersede call with `statement` validates, one with an empty statement does not, and the snapshot comparison passes with only optional additions
- Proof: `test_tool_contract__supersede_statement_input__contract_accepts_the_statement`

### Requirement: Reference inputs
THE SYSTEM SHALL accept an optional `references` array, of at most 10 items of `{domain, external_id, label}`, on each `memory_remember` claim and on `memory_draft_note`, and SHALL accept `references` as one more value of `memory_get`'s `include`; these are optional additions, so tools v1 stays compatible.

#### Scenario: Contract accepts references
- **WHEN** the contract is loaded
- **THEN** a claim and a draft with `references` validate, an item missing `external_id` does not, `include: ["references"]` validates, and the snapshot comparison passes with only optional additions
- Proof: `test_tool_contract__reference_inputs__contract_accepts_references`

### Requirement: Reference fields described
The descriptions of `memory_recall`, `memory_search`, `memory_context` and `memory_review` SHALL say that cited references' labels are returned in `references`.

#### Scenario: Descriptions name references
- **WHEN** the contract is loaded
- **THEN** each of those four descriptions mentions `references`
- Proof: `test_tool_contract__reference_fields_described__descriptions_name_references`

### Requirement: Alias review kind
`memory_review`'s `kinds` input SHALL accept `alias` as one more value, which keeps tools v1 compatible because it only accepts more.

#### Scenario: Contract accepts the alias kind
- **WHEN** the contract is loaded
- **THEN** `kinds: ["alias"]` validates and the snapshot comparison passes with only additions
- Proof: `test_tool_contract__alias_review_kind__contract_accepts_the_alias_kind`
