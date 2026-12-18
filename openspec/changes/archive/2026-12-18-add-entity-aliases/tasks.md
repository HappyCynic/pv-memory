# Tasks: add-entity-aliases

## 1. Schemas and contract
- [x] 1.1 `records.schema.json`: `entity` and `alias_proposal`; `RECORD_DEFS`. Proofs: `test_records__entity_and_alias_proposal_records__*`
- [x] 1.2 `tools.v1.json`: `alias` in `memory_review` kinds. Proof: `test_tool_contract__alias_review_kind__contract_accepts_the_alias_kind`

## 2. Storage
- [x] 2.1 obsidian codec: entity decoding by location, encoding without derived fields, folders for `entity` and `alias_proposal`. Proof: `test_records__entity_and_alias_proposal_records__hub_note_read_as_an_entity`
- [x] 2.2 `storage/port.py` `MACHINE_OWNED`: `entity: aliases`, `alias_proposal: review`. Proof: `test_storage_port__entity_aliases__alias_written_to_the_note`

## 3. Write path
- [x] 3.1 `core/canonical.py`: alias map, the order of matching, `Key.proposed`. Proof: `test_write_path__alias_match__alias_attaches_the_claim`
- [x] 3.2 `core/writes.py`: candidates with entities, proposals, alias-aware `_current`. Proofs: the `near_miss_proposes` scenarios

## 4. Reads and review
- [x] 4.1 `core/recall.py`: windows by entity, `merged_into` closes the window, a claim found by its entity's name, the `alias` review item. Proofs: `test_recall__currency_across_aliases__*`, `test_recall__alias_review_items__*`

## 5. Verdict
- [x] 5.1 `core/verdicts.py`: approve (note, duplicates, supersession) and reject. Proofs: the `alias_verdict` scenarios

## 6. Docs
- [x] 6.1 ADR-019, the design doc (Canonicalize, Entity hubs), the entities README in the mem-core template, `CHANGELOG.md`, `SPEC.md`.

## 7. Checks
- [x] 7.1 `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src`, `openspec validate --all --strict`.
- [x] 7.2 Live test after release (maintainer): a near-miss name is asked about in review, and approving it combines the facts.
