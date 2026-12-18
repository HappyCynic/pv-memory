# Proposal: rebuild-access-journal

Implements [#24](https://github.com/HappyCynic/pv-memory/issues/24). Part of release v0.6.0 (maintainer, 2026-12-17).

## Why

The goal is a server on a disposable Docker host, where nothing on the host is unrebuildable.
- **Already rebuildable:** the index is a cache, and the write-ahead log empties at every flush.
- **Not rebuildable:** the access journal (`journal.sqlite`). Recall's ranking reads it: the use, distrust and reviewed events behind activation and tiers.
  - The flusher copies those events to `mem-system/journal/<day>.jsonl`, but nothing reads the copies back.
  - Feedback notes are copied nowhere.
- **A second gap:** mem-system itself sits on the same data volume by default. When it is missing, the store starts an empty repo even when a backup remote is configured, so a new host starts with no history at all.

## What Changes

- **Notes are drained too.** Feedback notes go to `mem-system/journal/notes/<day>.jsonl`, in their own files beside the event files.
- **mem-system is cloned when missing.** With `PV_MEMORY_SYSTEM_REPO` set, the system store clones its remote when the local repo is missing. It starts an empty repo only when the remote is empty or cannot be reached; that case is logged.
- **The journal is rebuilt from mem-system:**
  - **Automatically:** at scheduler start, when the journal holds fewer drained events or notes than mem-system does. That covers a new volume, or an old copy of `journal.sqlite`.
  - **By hand:** with `pv-memory journal-rebuild`.
- **How a rebuild works:**
  1. Drop every row already drained, and every row restored by an earlier rebuild.
  2. Load every line from mem-system, marked as restored.
  3. Keep the events and notes that have not been drained yet, such as uses the server recorded before the scheduler started.
  
  Restored rows are never drained again. The result gives the same activation and tiers as the journal it replaces.
- **Out of scope:** context handles and handoff checkpoints. They are short-lived, so they are lost with the volume. Clients get a new handle from `memory_context`, and open handoffs are lost. This is documented.

## Decisions (maintainer, 2026-12-17)

- **Where:** at scheduler start, plus a command.
- **Notes:** their own files.
- **Handles and checkpoints:** out of scope.

## Choices made here

- **"Behind" is detected by counting.** The journal stores how many event lines and note lines are known to be in mem-system (`meta`: `system_events`, `system_notes`), updated on every drain and every rebuild. A rebuild runs when mem-system holds more lines than that count.
  - An existing deployment has no count yet, so its first start after upgrading rebuilds once. That is harmless: it replaces the drained rows with the same rows.
- **Schema:** `events` and `notes` gain `restored` and `drained` flags, added on open to an existing `journal.sqlite`; the old rowid marks become the `drained` flag.
- **Cloning mem-system** is the fix for the second gap above; #24 assumed mem-system survives the volume, and by default it does not.

## Capabilities

### New Capabilities
- `access-journal`: draining, rebuilding, cloning the system store.

## Impact

- **Code:**
  - `storage/journal.py`: the column, counts, restore and notes drain;
  - `storage/system.py`: clone when missing;
  - `core/flush.py`: the notes drain, and `rebuild_journal`;
  - `jobs/scheduler.py`: rebuild at start;
  - `adapters/cli.py`: `journal-rebuild`.
- **Docs:**
  - the design doc (Jobs, mem-system);
  - `deploy/` comments;
  - `CHANGELOG.md`;
  - `SPEC.md`.
