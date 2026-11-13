# Change: add-vault-foundation (Phase 0)

## Why

Every later phase reads and writes memory through the storage port, so the port, the canonical record rules and the first backend must be fixed and verifiable before anything depends on them. Design sections: Storage backends; Record model; Obsidian backend; Sync and conflict model.

## What Changes

- The read half of the storage port: canonical records, config and schema stamp by name, a capability profile, and backend selection from server configuration
- Runtime checks that keep the server correct on a real store: the schema stamp, config validation, and skipping records that lack required fields, with layered findings
- Build-time conformance tests for everything the project ships: flat records, the Agent Skills format, no secrets in shipped content, template layout, claim naming, the capability profile and the dashboards
- The obsidian backend, in files and git sync modes: a codec from Markdown with flat YAML frontmatter and wikilinks to canonical records, claim naming, vault templates for mem-core, mem-episodes and mem-system, optional Bases dashboards shipped in the backend package, `.gitignore` rules, and a watcher that checks each vault every 2 minutes (modification times in files mode; fetch and fast-forward in git mode) and logs sync lag
- `pv-memory vault-check`, which runs exactly the checks the server runs when it opens a store, reporting which layer produced each finding
- A setup guide for both sync modes (per ADR-005); device sync clients are each deployment's choice

## Capabilities

### New Capabilities

- `storage-port`: how core reaches storage. Backend selection, canonical reads, the capability profile, and the rule that core never imports a backend
- `records`: the format-neutral rules for canonical records and config, at runtime and in the conformance tests, whatever backend holds them
- `backends/obsidian`: the reference backend. Codec, config location, optional dashboards, sync modes, change detection, and the conformance of its templates and naming

### Modified Capabilities

None. `openspec/specs/` is empty.

## Impact

- Code: `src/pv_memory/storage/port.py`, `src/pv_memory/storage/backends/` (the obsidian package absorbs `storage/vault.py`), `src/pv_memory/core/records.py`, `src/pv_memory/adapters/cli.py`, `src/pv_memory/jobs/watcher.py`
- Tests: existing `test_vault__*` tests move to the new capability prefixes
- Docs: `docs/setup-obsidian.md`
- No MCP tools yet. pv-memory writes nothing to any store yet.

## Gate

An edit made on a mobile device is visible in the server's vault within 15 minutes, three times out of three.
