# instructions Specification

## Purpose
Each client's account-level instructions are generated from its scope, the authority registry and pinned memory, never written as fixed text, and served with a revision by the CLI and the `memory://instructions/{client}` resource.

## Requirements

### Requirement: Generated from config
THE SYSTEM SHALL generate each client's account-level instructions from that client's scope and the authority registry, with no fixed instruction text: the client's name, write steps matching its write mode (or the read-only "Memory candidates" variant), a review step only when the scope allows verdicts, each domain routed to the master the registry names, and a built-in memory step matching the scope's `built_in_memory` setting, read as `keep_out` when absent.

#### Scenario: Masters come from the registry
- **WHEN** instructions are generated for a client while the registry maps calendar and contacts to pim-server and pantry to pantry-server
- **THEN** the text routes those domains to those servers and names the client in the memory_context step
- Proof: `test_instructions__generated_from_config__masters_come_from_registry`

#### Scenario: Read-only scope gets candidates variant
- **WHEN** instructions are generated for a client whose write mode is none
- **THEN** the text asks for a "Memory candidates" block and never mentions memory_remember
- Proof: `test_instructions__generated_from_config__read_only_scope_gets_candidates_variant`

#### Scenario: Verdict step follows scope
- **WHEN** instructions are generated for a client that may record verdicts and for one that may not
- **THEN** only the first mentions memory_verdict
- Proof: `test_instructions__generated_from_config__verdict_step_follows_scope`

#### Scenario: Unknown client refused
- **WHEN** instructions are requested for a client absent from the scopes config
- **THEN** the request is refused, naming the known clients
- Proof: `test_instructions__generated_from_config__unknown_client_refused`

#### Scenario: Template fits every client
- **WHEN** instructions are generated from the template store for each configured client
- **THEN** each fits that client's character budget
- Proof: `test_instructions__generated_from_config__template_vault_fits_every_client`

#### Scenario: Built-in memory follows scope
- **WHEN** instructions are generated for a client with `built_in_memory: keep_out`, one with the setting absent, and one with `built_in_memory: allowed`
- **THEN** the first two tell the client to keep personal facts out of its built-in memory, and the third has no such step and still names pv-memory as the system of record
- Proof: `test_instructions__generated_from_config__built_in_memory_follows_scope`

#### Scenario: Onboarding offered by clients that may configure
- **WHEN** instructions are generated for a client that may record verdicts and for one that may not
- **THEN** only the first tells the agent to offer the `onboarding` prompt, naming the client, when `memory_context` reports `onboarding: "pending"`
- Proof: `test_instructions__generated_from_config__onboarding_offered_by_clients_that_may_configure`

### Requirement: Pins from memory
THE SYSTEM SHALL add pinned records as standing constraints only when the client's read labels allow their sensitivity, treating an unlabeled pin as personal, and SHALL drop and count pins that do not fit the client's character budget. WHEN a pin's `approved_rev` no longer matches its content, THE SYSTEM SHALL include it marked as edited since the user approved it, and count it, as recall flags it.

#### Scenario: Filtered by read labels
- **GIVEN** pins labelled general and health, and one unlabeled pin
- **WHEN** instructions are generated for a client that reads only general, and for one that reads general and personal
- **THEN** the first shows only the general pin, and the second also shows the unlabeled pin; neither shows the health pin
- Proof: `test_instructions__pins_from_memory__filtered_by_read_labels`

#### Scenario: Dropped when over budget
- **WHEN** twenty readable pins exceed the budget
- **THEN** the text still fits, and included plus dropped equals twenty
- Proof: `test_instructions__pins_from_memory__dropped_when_over_budget`

#### Scenario: Lapsed pin marked
- **WHEN** instructions are generated with an approved pin, and again after its statement is edited
- **THEN** the first shows the pin unmarked, and the second shows the edited statement marked "(edited since the user approved it)" and counts one lapsed pin
- Proof: `test_instructions__pins_from_memory__lapsed_pin_marked`

### Requirement: Revision and surfaces
THE SYSTEM SHALL label generated instructions with a content revision, and serve the same text and revision from the CLI and the `memory://instructions/{client}` resource.

#### Scenario: Resource matches CLI
- **WHEN** a client reads `memory://instructions/claude` and the CLI generates instructions for claude from the same store
- **THEN** both return the same text and revision
- Proof: `test_instructions__revision_and_surfaces__resource_matches_cli`

#### Scenario: Over budget fails the CLI
- **WHEN** the CLI generates text longer than the client's budget
- **THEN** it prints the text and exits non-zero, naming the length and the budget
- Proof: `test_instructions__revision_and_surfaces__over_budget_fails_cli`

### Requirement: Inbox step
WHERE a client's scope allows verdicts and writes, THE SYSTEM SHALL add to its generated review step that an inbox item's facts are recorded with `memory_remember` as `user_inbox` before the user's verdict is recorded, without growing the instructions it generates; the rule to quote the note's own words SHALL travel in the `memory_review` description, the protocol skill and the `inbox_quote_found` refusal. Other clients' instructions SHALL not mention the inbox step.

#### Scenario: Review step covers the inbox
- **WHEN** instructions are generated for a client that may record verdicts and write, and for one that may not record verdicts
- **THEN** only the first mentions `user_inbox`, and both fit the template's character budget
- Proof: `test_instructions__inbox_step__review_step_covers_the_inbox`

### Requirement: Drafting step
WHEN a client's scope allows `inbox_draft` and the client may write and record verdicts, THE SYSTEM SHALL add to its inbox review step a sentence saying to file facts from documents or transcripts with `memory_draft_note` first (the tool's description carries the rest of the procedure); WHEN the scope does not allow it, the sentence SHALL be absent.

#### Scenario: Step follows scope
- **WHEN** instructions are generated for a client allowed `inbox_draft` and for one that is not
- **THEN** only the first names `memory_draft_note`, and the template's `claude`, which may draft, stays within its 1,500-character budget
- Proof: `test_instructions__drafting_step__step_follows_scope`

### Requirement: Authority line follows client scope
WHEN a client's instructions are generated, THE SYSTEM SHALL list in the authority line only the domains that apply to that client.

#### Scenario: Scoped domain omitted
- **GIVEN** a domain scoped to another client
- **WHEN** instructions are generated for a client outside that scope
- **THEN** the authority line does not name the domain
- Proof: `test_instructions__generated_from_config__scoped_domain_omitted`

### Requirement: Room within the budget
THE SYSTEM SHALL generate instructions that, for a client allowed every write kind and verdicts against a registry of twelve domains across four masters, fit the default character budget with room for one 100-character pinned constraint, while still stating every rule.

#### Scenario: Worst case fits with a pin
- **WHEN** such a client's instructions are rendered with one 100-character pin
- **THEN** the pin is included, the text fits 1,500 characters, and it still names memory_context, memory_recall, authority_hints, memory_remember, user_quote, memory_log_episode, memory_feedback, memory_supersede, memory_forget, memory_review, memory_verdict, user_inbox, memory_draft_note and the onboarding prompt
- Proof: `test_instructions__room_within_the_budget__worst_case_fits_with_a_pin`
