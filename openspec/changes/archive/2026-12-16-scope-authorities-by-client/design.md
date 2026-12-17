# Design: scope-authorities-by-client

## Decisions

- **`Domain.clients`:** a `frozenset[str] | None`, where `None` means every client. `Registry.for_client(client)` filters on it. The registry stays one object, built from the config on each call as now.
- **Hints:**
  - `recall._matches` uses `registry.for_client(client).hints(query)`.
  - `context` uses `for_client(client).summary()`.
  - The readable-claim filter keeps using the global `blocked_predicates`, so a mastered predicate is never returned to any client.
- **Blocked write (`writes._authority(memory, predicate, client)`):**
  - Use the client's domains that block the predicate, or all blocking domains when the client has none.
  - The receipt keeps `authority` (the first hint) and adds `authorities` when there is more than one.
  - Blocking itself still reads the global set in the rules engine (`not_mastered`), so no gate changes.
- **Notes:** `hint()` appends `notes` to the action when the domain has read tools, and uses `notes` alone when it has none, as now. `summary()` entries gain `notes` when it is set.
- **Instructions:** `_authority_line(authorities, client)` skips domains whose `clients` exclude the client.
- **Configuration check:** after applying operations, every name in a domain's `clients` must be a client in the resulting scopes config. Otherwise the problem is `authorities/domains/<d>/clients` under `config_invalid`, with the defined clients listed. This catches a typo, and it also catches removing a client that a domain still names.

Core stays backend-neutral: everything here reads the canonical configs. Every gate still goes through `core/rules.py`: the configuration cross-check reports through the existing `config_invalid` check.
