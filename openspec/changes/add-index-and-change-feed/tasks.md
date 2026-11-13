# Tasks: add-index-and-change-feed

- [x] 1. Add `get(id)` and `changes(since)` to the `Store` protocol; implement them in obsidian for every sync mode (git diff in git mode, the bare clone's diff with decrypted paths in encrypted mode, modification times in files mode), decoding through the codec. Tests: `test_storage_port__single_record_reads__*`, `test_storage_port__change_feed__*`.
- [x] 2. Implement `storage/index.py`: schema, FTS5, the sqlite-vec column behind an embedder interface with a fake for tests, full rebuild from `records(type)`. Test: `test_index__rebuildable__*`.
- [x] 3. Extend `jobs/watcher.py` to read the change feed, keep the cursor and update the index incrementally. Test: `test_index__change_feed_indexing__*`.
- [x] 4. Leave records matching a secret pattern out of the index and report them, reusing `core/scrubber.py`. Test: `test_index__secrets_never_indexed__*`.
- [x] 5. Specify `fetch()`, which Phase 0 added to the `Store` protocol without a storage-port requirement: add the port-level test, parametrized over obsidian's sync modes. Test: `test_storage_port__fetch__arrivals_after_a_remote_change`.
