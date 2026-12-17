# authority Specification

## Purpose
Authority hints route questions about data another server masters to that server. The registry in `_system/authorities.md` names each domain's master and the predicates memory never stores, and it reloads when the config changes through the change feed.

## Requirements

### Requirement: Authority hints
WHEN a recall query falls in a domain mastered by another server, THE SYSTEM SHALL return an authority hint naming the master server and action, beside any memory-owned context.

#### Scenario: Pantry question
- **WHEN** a client asks what is in the pantry
- **THEN** the result carries a hint for the pantry master (inventory-server in the seeded registry) and no stock values
- Proof: probes `auth-001` to `auth-005`

### Requirement: Registry reload
WHEN the authorities config changes in the core store, THE SYSTEM SHALL reload the registry without a restart.

#### Scenario: New domain added
- **WHEN** a reminders entry is added and the watcher reads the change feed
- **THEN** reminder queries return a hint for the new master
- Proof: `test_authority__registry_reload__new_domain_added`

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

### Requirement: Blocked write offers a reference
WHEN a write is blocked by a mastered predicate and the blocking domain lists `reference` in `memory_may_store` and the client's `may_write` includes `reference`, THE SYSTEM SHALL add to that hint's action that the client may store the user's statement under another predicate and cite the master's record in `references`.

#### Scenario: Hint names the reference alternative
- **WHEN** a client that may write references remembers an `event_time` claim for a calendar that allows references
- **THEN** nothing is stored and the hint's action mentions citing the record in `references`
- Proof: `test_authority__blocked_write_offers_a_reference__hint_names_the_reference_alternative`

#### Scenario: No mention without reference
- **WHEN** the blocking domain does not allow references
- **THEN** the hint's action does not mention references
- Proof: `test_authority__blocked_write_offers_a_reference__no_mention_without_reference`
