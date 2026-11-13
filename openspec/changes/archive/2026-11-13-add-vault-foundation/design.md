# Design notes: add-vault-foundation

## Three capabilities

Phase 0 is split along the port, so each requirement sits with the thing it guards:

```text
  storage-port            records                    backends/obsidian
  how core reaches        rules every canonical      how one notes app
  storage                 record obeys               holds records
```

- `storage-port` owns the backend-neutral-core rule. `core-architecture` (Phase 1) owns the thin-front-ends and rules-engine rules. Both are architecture rules, but this one protects the port and ships with it.
- Backends live under the nested path `backends/<name>`, matching `src/pv_memory/storage/backends/<name>/`. A later backend adds `backends/notion` or `backends/logseq-git` beside it.
- Proof names use the last path segment with hyphens as underscores: `test_obsidian__<requirement>__<scenario>`.
- The `records` and `storage-port` specs never mention YAML, wikilinks or file paths. Native formats appear only in `backends/obsidian`.

## The port's read half

- Phase 0 ships `records(type)`, `read_config(name)`, `stamp()` and `capabilities()` on the `Store` protocol in `storage/port.py`. Two further read operations proved necessary during implementation: `entries()` yields every stored item with an opaque location (or the reason it could not be decoded), so `vault-check` can point a user at it; and `fetch()` brings the server's copy up to date and returns the revisions that arrived, so the watcher stays in `jobs/` and calls core. A missing config is the port's `ConfigMissing` exception, which preflight reports as a backend finding. The write half (`get`, `apply`, `changes`, `history`, `forget`, `purge`) and the blob port arrive with the phases that need them.
- `storage.backends.open_store(kind, location)` is the only way to obtain a store. The kind comes from `PV_MEMORY_BACKEND` or the CLI's `--backend`, never from vault content, because pv-memory must know the backend before it can read the vault.
- The capability profile is a frozen mapping declared in each backend's code. obsidian declares one per sync mode (ADR-005), selected by `PV_MEMORY_OBSIDIAN_SYNC` (files by default). Both declare properties flat, append emulated, generated_regions fenced, attachments linked, views native and residency self_hosted. Files mode adds history none, change_feed poll, proposals staged, purge best_effort and writes check_then_write; git mode adds history git, change_feed diff, proposals branch, purge rewrite and writes conditional (a refused push is Git's atomic stale-base check). A sync service or Git remote off the server host makes a deployment's residency cloud; that is deployment configuration (ADR-011), not the backend's declaration. An unknown sync mode is refused like an unknown backend.
- `storage/vault.py` (`Vault`, `GitClone`) is Obsidian- and Git-specific, so it moves into `storage/backends/obsidian/`. Nothing outside that package imports it.

## Runtime checks and build-time checks

A check runs at runtime only when failing it would make the server misbehave on a real store. Checks that a shipped artifact conforms to a spec or standard run in the test suite and CI, and the runtime never repeats them.

| Check | When | Why there |
| --- | --- | --- |
| Unknown backend | Runtime, refuse | The store cannot be opened |
| Schema stamp | Runtime, refuse | A newer store's rules would be ignored |
| Config validation | Runtime, refuse | Scopes, authorities and policies drive every decision |
| Config file missing (obsidian) | Runtime, refuse | Same |
| Required record fields | Runtime, skip and report | Currency and recall need them; one bad record must not take down the store |
| Capability profile complete | Test | A backend's declaration is code; it changes only with a release |
| Core imports no backend | Test | Architecture rule |
| Flat records, Agent Skills format | Test, over templates, fixtures and `skills/` | Conformance; a nested field or a loose skill does not break the server |
| Secrets in shipped content | Test | Conformance of what the repo ships. Secrets in a user's store are a runtime concern for the index (Phase 1) and the write path (Phase 2) |
| Template layout, `.gitignore` | Test | Only the config files are required at runtime |
| Claim file naming | Test, over fixtures and later the encoder | Records are identified by `id`, so a renamed file still reads |
| Dashboards ship and parse | Test | Installing them is optional |

Conformance tests reuse the same check functions as `vault-check` where one exists, so the two never disagree. They are ordinary pytest tests; no marker or separate runner is needed.

## vault-check is the runtime preflight

```text
  location --> open_store --> stamp + config --> decode records --> required fields --> findings
               (backend)      (refuse on error)   (codec)            (skip and report)
```

- `vault-check` runs exactly the checks the server runs when it opens a store, and nothing more, so a clean `vault-check` means the server will open the store.
- A finding is `{layer, location, rule, severity, message}`. `layer` is `backend` or `records`. `location` is the record id when the codec decoded one, plus the backend's native location (a path for obsidian) so a user can find it.
- The CLI stays a thin front end: it calls one core function and prints the findings. Exit code 0 with no error-level findings, 1 otherwise.

## Canonical rules live in core

- `core/records.py` holds the format-neutral rules: required fields from `schemas/records.schema.json`, config validation against `schemas/config.schema.json`, and the supported schema versions (`SUPPORTED_SCHEMAS`). The flatness and Agent Skills checks live there too, but only the test suite calls them.
- Schema validation uses `jsonschema`, already a runtime dependency. It reads only local files and sends nothing off the host.
- The conformance secret check reuses `core/scrubber.py`, so the test suite, the Phase 1 index and the Phase 2 write path share one set of patterns.

## obsidian specifics

- The codec (`storage/backends/obsidian/codec.py`) is the only place YAML and wikilinks are parsed. Phase 0 decodes; encoding arrives with the write path.
- Link fields decoded in Phase 0: `subject` and the entries of list-valued link fields such as `evidence` and `attachments` when written as wikilinks.
- Config blocks are the first fenced `yaml` block in each `_system/*.md` file. The schema stamp is `pv_memory_schema` in the frontmatter of `_system/policies.md`.
- Dashboards ship in `storage/backends/obsidian/dashboards/` and are not part of `vault-templates/`. Installing them is optional, and nothing in pv-memory reads them. Phase 0 writes nothing to a vault, so the setup guide offers copying them into `_system/dashboards/` as an optional step. If the write path later installs them, it does so only when the backend config opts in.
- The watcher (`pv-memory watch`) holds each store open across passes. In git mode each pass fetches, fast-forwards the working tree and logs commit-to-pull lag; a clone that cannot fast-forward fails the pass and is never merged. In files mode the first pass records each note's modification time and later passes log the notes whose time moved; deletions carry no time and are not logged. Encrypted mode works as git mode against a remote encrypted the way the Fit plugin encrypts it (`fit.py`, matching Fit's `src/encryption.ts`): the server keeps a bare clone in `.pv-memory/` and decrypts each new tree into the vault folder, tracking what it wrote in a manifest so only those files are replaced or removed. Neither mode diffs or indexes yet; `changes(since)` arrives in Phase 1. Tests use a temporary bare repo or a temporary folder, never a real remote.

## Risks

- Skipping records with missing fields could hide data from recall without the user noticing. `vault-check` and, from Phase 1, the weekly report list every skipped record.
- The canonical record and the codec could drift apart. The Phase 0 codec only decodes, so a round-trip test cannot exist yet; the conformance suite adds it when encoding lands.
- Bases syntax may change between Obsidian releases. The dashboard test checks structure only, so the setup guide must say to open each dashboard once on a device.
