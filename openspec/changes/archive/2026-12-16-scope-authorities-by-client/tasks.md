# Tasks: scope-authorities-by-client

- [x] 1.1 Add an optional `clients` list (client names) to authority domains in `schemas/config.schema.json`; add a commented example to the template's `_system/authorities.md`. Test: `test_records__shipped_content__templates_conform`.
- [x] 1.2 In `core/authority.py`: `Domain.clients`, `Registry.for_client`, notes in hint actions and summary entries. Tests: `test_authority__client_scoped_domains__*`, `test_authority__hint__notes_included_with_read_tools`.
- [x] 1.3 Use `for_client` in recall hints and the context summary (`core/recall.py`), and in `writes._authority`, with the global fallback and the `authorities` list. Tests: `test_write_path__mastered_predicate__hint_names_the_clients_master`, `test_authority__blocked_write__two_hints_returned`.
- [x] 1.4 Filter `instructions._authority_line` by client. Test: `test_instructions__generated_from_config__scoped_domain_omitted`.
- [x] 1.5 Cross-check domain `clients` against scopes in `configuration.check`. Test: `test_configuration__domain_clients_are_configured_clients__unknown_client_refused`.
- [x] 1.6 Update the design doc's Authority section and `CHANGELOG.md`.
