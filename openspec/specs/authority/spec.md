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
