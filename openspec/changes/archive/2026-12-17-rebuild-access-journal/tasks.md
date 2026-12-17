# Tasks: rebuild-access-journal

## 1. Storage
- [x] 1.1 `storage/journal.py`: the `restored` column and its migration, note draining, counts, `restore`. Proofs: `test_access_journal__rebuilt__undrained_events_kept`, `test_access_journal__rebuilt__journal_from_before_upgrade`
- [x] 1.2 `storage/system.py`: clone when missing; journal lines. Proof: `test_access_journal__cloned__missing_store_cloned`

## 2. Core and jobs
- [x] 2.1 `core/flush.py`: notes drained; `rebuild_journal`. Proofs: `test_access_journal__journal_copied__notes_drained_beside_events`, `test_access_journal__rebuilt__lost_journal_rebuilt`, `test_access_journal__rebuilt__current_journal_left_alone`
- [x] 2.2 `jobs/scheduler.py`: rebuild at start; `adapters/cli.py`: `journal-rebuild`.

## 3. Docs and checks
- [x] 3.1 Design doc (Jobs, mem-system), `deploy/` compose comments, `CHANGELOG.md`, `SPEC.md`.
- [x] 3.2 `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src`, `openspec validate --all --strict`.
