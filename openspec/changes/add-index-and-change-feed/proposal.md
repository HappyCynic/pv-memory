# Change: add-index-and-change-feed (Phase 1, slice 1 of 3)

## Why

Recall needs a fast, rebuildable view of every store, kept current as the user edits in their notes app. The index must be fed only through the storage port, so it works the same on every backend. Design sections: Storage backends (the storage port); pv-memory MCP server (index, watcher); Read path.

## What Changes

- The storage port's `fetch()`, added in Phase 0, gets its requirement; the port gains `get(id)` and `changes(since)`; obsidian implements the change feed in every sync mode (git diff, the bare clone's diff with decrypted paths, or modification times), decoding through its codec
- A SQLite index with FTS5 and sqlite-vec, built from `records(type)` through the port, rebuildable at any time
- The watcher reads the change feed every 2 minutes and updates the index incrementally
- Records matching a secret pattern are left out of the index and reported

Out of scope: ranking, recall, tools (later slices); embeddings beyond the interface ADR-004 needs.

## Capabilities

### New Capabilities

- `index`: the rebuildable search index and how store changes reach it

### Modified Capabilities

- `storage-port`: adds single-record reads and the change feed

## Dependencies

- `add-vault-foundation` archived first, so `storage-port` exists in `openspec/specs/`
- ADR-004 (embedding model) decided before the vector column is filled; until then, tests use a fixed fake embedder

## Impact

- Code: `storage/port.py`, `storage/backends/obsidian/`, `storage/index.py`, `jobs/watcher.py`

## Gate

Contributes to the Phase 1 gate in SPEC.md; measured in `add-read-tools`.
