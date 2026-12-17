# Design: rebuild-access-journal

## Journal storage
- **Per-row flags:** `events` and `notes` carry `restored` and `drained` flags instead of a rowid mark. SQLite reuses row ids once the highest rows are deleted, which a rebuild does, so a rowid mark could hide a new event from the drain.
- **Migration on open:** a journal from before this change gains both columns, and its rows up to the old `drained` and `drained_notes` marks are set as drained.
- **`undrained()` and `undrained_notes()`** read rows with `drained = 0` and `restored = 0`, and return their row ids.
- **`mark_drained` and `mark_notes_drained`** take those ids, and add their count to `system_events` or `system_notes`.
- **`restore(events, notes)`**, in one transaction:
  1. Delete rows that are restored or drained.
  2. Insert the given rows with `restored = 1`, in file order.
  3. Set `system_events` and `system_notes` to the counts given.
  
  Rows not yet drained stay, so they still drain later. Recall orders by `at, rowid`; restored rows keep file order, and file order is drain order.

## mem-system
- **`SystemStore.ensure()`:** when the repo is missing and a remote is set, `git clone` it. On failure (no network, an empty remote), log a warning, `git init` and add the remote, as before.
- **`SystemStore.lines(prefix)`:** every JSONL row under `journal/` (events) or `journal/notes/` (notes), in file-name order, then line order.

## Rebuild
`core.flush.rebuild_journal(journal, system, force=False) -> Rebuilt | None`:
1. Ensure the store exists.
2. Count the event and note lines.
3. If neither count is above the journal's (or `force` is set), restore.
4. Return the counts, or None when nothing was needed.

The scheduler calls it once before its loop, and logs the result. `pv-memory journal-rebuild` calls it with `force=True` and prints the counts.

## Drain
`drain_journal` now also drains notes into `journal/notes/<day>.jsonl`. Both are committed with the flush, as events are today.
