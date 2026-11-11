# Design notes: add-index-and-change-feed

- The index is a cache. Its only input is canonical records and revisions from the port, so it carries no backend paths and can be deleted and rebuilt at any time.
- `changes(since)` returns canonical records with revisions and a new opaque cursor. On obsidian-git the cursor is a commit hash, and the feed is `git fetch` plus `git diff --name-status <cursor>..origin/main`, with each changed file decoded by the codec. Deletions arrive as tombstone entries carrying the record id.
- The watcher stores the cursor in the index, so a restart resumes rather than rebuilds.
- Records skipped by the Phase 0 required-field rule and records matching a secret pattern are both reported as findings and never indexed. Secret findings name the record and pattern, never the value.
- Embeddings sit behind a small interface; tests use a deterministic fake. ADR-004 picks the real model.
- Tests use a temporary bare repo and clone; no real remote.
