# Tasks: show-reference-labels

## 1. Reads
- [x] 1.1 `core/recall.py`: `reference_entry`, the review item's `references`. Proof: `test_recall__reference_labels_in_review__drafted_note_lists_what_it_cites`
- [x] 1.2 `core/recall.py`: the table in `_fill`, `RecallResult`, `search` and `Context`. Proofs: the `reference_table_in_responses` scenarios

## 2. Contract
- [x] 2.1 `schemas/tools.v1.json`: descriptions. Proof: `test_tool_contract__reference_fields_described__descriptions_name_references`

## 3. Docs and checks
- [x] 3.1 `CHANGELOG.md`, `SPEC.md`.
- [x] 3.2 `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src`, `openspec validate --all --strict`.
