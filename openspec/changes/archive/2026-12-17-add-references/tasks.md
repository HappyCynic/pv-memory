# Tasks: add-references

## 1. Contract and schemas
- [x] 1.1 `schemas/tools.v1.json`: a `references` item definition (`domain`, `external_id`, `label`, all required, no other fields, maxItems 10) on `memory_remember` claims and on `memory_draft_note`; `references` in `memory_get`'s `include`; descriptions. Proof: `test_tool_contract__reference_inputs__contract_accepts_references`
- [x] 1.2 `schemas/records.schema.json`: `references` on semantic, quarantine, pin_request and inbox_note. Proof: `test_records__reference_citations__cited_references_validate`

## 2. Rules and writes
- [x] 2.1 `core/rules.py`: `Check.REFERENCES_ALLOWED`, its function, in the write and draft gates. Proofs: the `references_allowed` scenarios
- [x] 2.2 `core/writes.py`: context for the check, scrubbing labels and ids, reuse within the client's read labels, creating References, citing them on claims, quarantine items and pin requests, the refusal. Proofs: the `claims_cite_references` scenarios
- [x] 2.3 `core/writes.py` `draft_note`: references on the note; `_claim` inherits the notes' references. Proofs: `test_inbox__drafted_notes_carry_references__claim_inherits_the_notes_references`, `..._draft_citing_a_domain_not_allowed_refused`
- [x] 2.4 `core/approvals.py`: `references` in `INBOX_USER_FIELDS`. Proof: `test_inbox__drafted_notes_carry_references__references_count_in_the_review_revision`
- [x] 2.5 `core/authority.py` and `_authority`: the reference alternative in the hint. Proofs: the `blocked_write_offers_a_reference` scenarios
- [x] 2.6 `adapters/mcp_server.py`: `references` on `memory_draft_note`.

## 3. Reads
- [x] 3.1 `core/recall.py`: `include: references` on `get`; reference ids in `compact`. Proofs: the `references_on_get_only` scenarios

## 4. Storage
- [x] 4.1 obsidian codec `file_path`: the domain folder, falling back to the id alone. Proof: `test_records__reference_citations__reference_filed_under_its_domain`

## 5. Docs
- [x] 5.1 Design doc (Authority, Write path), `docs/clients.md`, the `pv-memory-protocol` skill, `CHANGELOG.md`, `SPEC.md` row (the plugin's copy of the skill kept identical).

## 6. Checks
- [x] 6.1 `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src`, `openspec validate --all --strict`.
- [x] 6.2 Live test after release (maintainer; see e2e-results.md): a work client cites a calendar event on a claim; `memory_get` with references shows it; recall does not show the external id.
