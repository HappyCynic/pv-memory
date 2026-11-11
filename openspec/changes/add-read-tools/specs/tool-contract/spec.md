# Delta for tool-contract

## ADDED Requirements

### Requirement: Complete v1 contract
THE SYSTEM SHALL publish twelve tools in `schemas/tools.v1.json`, each with an input schema, a description that carries its usage rule, and annotations.

#### Scenario: Contract shape
- **WHEN** the contract file is loaded
- **THEN** it lists exactly the twelve `memory_*` tools, read tools have `readOnlyHint: true`, and `memory_forget` has `destructiveHint: true`
- Proof: `test_tool_contract__complete_v1__contract_shape`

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
- **THEN** no property is named `path`, `file`, `page_id` or `block_id`, and `client` accepts any configured client name
- Proof: `test_tool_contract__backend_neutral_surface__no_backend_identifiers`

### Requirement: Attachment metadata only
WHEN a read tool returns a record that cites attachments, THE SYSTEM SHALL return each attachment's id, name, media type, size, digest and extraction status, and SHALL never return file bytes, upload targets or download URLs in model-visible fields.

#### Scenario: Get with attachments
- **WHEN** a client calls `memory_get` with `include: [attachments]` on a claim citing one attachment
- **THEN** the result lists that attachment's metadata, and no field holds bytes or a URL
- Proof: `test_tool_contract__attachment_metadata_only__get_with_attachments`
