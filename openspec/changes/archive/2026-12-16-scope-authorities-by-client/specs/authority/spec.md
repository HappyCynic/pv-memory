# Spec Delta: authority

## ADDED Requirements

### Requirement: Client-scoped domains
WHEN an authority domain lists `clients` and the calling client is not among them, THE SYSTEM SHALL omit that domain from the client's recall hints and context summary; a domain without `clients` SHALL apply to every client.

#### Scenario: Work client sees only its calendar
- **GIVEN** `calendar` scoped to `claude` and `calendar-work` scoped to `claude-work`, both with the keyword "meeting"
- **WHEN** `claude-work` recalls "When is my next meeting?"
- **THEN** the only calendar hint names `calendar-work`'s master, and the context summary for `claude-work` lists `calendar-work` and not `calendar`
- Proof: `test_authority__client_scoped_domains__work_client_sees_only_its_calendar`

#### Scenario: Unscoped domain applies to everyone
- **WHEN** a domain has no `clients` list
- **THEN** every client gets its hint
- Proof: `test_authority__client_scoped_domains__unscoped_domain_applies_to_everyone`

### Requirement: Blocked write names the client's master
WHEN a write is blocked by a mastered predicate, THE SYSTEM SHALL return a hint for each of the client's domains that block it, or, when none of the client's domains block it, for each domain that does; THE SYSTEM SHALL NOT store the item in either case.

#### Scenario: Hint names the client's master
- **GIVEN** `calendar` (personal server) and `calendar-work` (work server) both block `event_time`, scoped to their clients
- **WHEN** `claude-work` remembers an `event_time` claim
- **THEN** nothing is stored and the hint names the work server
- Proof: `test_write_path__mastered_predicate__hint_names_the_clients_master`

#### Scenario: Two of the client's domains block it
- **WHEN** two domains the client can use both block the predicate
- **THEN** the receipt's `authorities` lists a hint for each
- Proof: `test_authority__blocked_write__two_hints_returned`

### Requirement: Notes reach clients
WHEN a domain has `notes`, THE SYSTEM SHALL include them in that domain's authority hint and context summary entry, whether or not the domain has read tools.

#### Scenario: Notes included with read tools
- **GIVEN** a contacts domain with read tools and notes naming a fallback directory
- **WHEN** a client recalls a contacts question
- **THEN** the hint's action ends with the notes, and the summary entry carries them
- Proof: `test_authority__hint__notes_included_with_read_tools`
