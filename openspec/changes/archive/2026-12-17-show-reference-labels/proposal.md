# Proposal: show-reference-labels

Implements [#54](https://github.com/HappyCynic/pv-memory/issues/54). Part of release v0.5.0 (maintainer, 2026-12-17).

## Why

v0.3.0 added references (#43): a claim or a drafted inbox note can cite a record another server masters, and memory keeps a pointer and a label. The label is the only human-readable part, and the two places references are read most don't show it:

- **Review.** A drafted note's review item does not show what the note cites. The user approves a note without seeing which meeting or message it claims to come from, even though the note's `references` are part of the revision they approve.
- **Recall.** Recall returns reference ids only. Answering "where did I learn this?" for ten claims takes ten `memory_get` calls.

## What Changes

- **Review:** an inbox review item gains `references`, a list with one entry for each reference on the note:
  - `{id, domain, label}` for a reference the client can read;
  - `{id, found: false}` for one it cannot read, or one that is missing.
- **Recall, search and context:** each response gains a top-level `references` map from id to `{domain, label}`. Every reference the returned items cite appears in it exactly once. A reference the client cannot read appears as `{found: false}`.
  - The items keep their reference ids.
  - In recall and context, the map counts against the token budget: an item's cost includes the map entries it adds.
- **Tool descriptions:** `memory_recall`, `memory_search`, `memory_context` and `memory_review` say what the field holds.
- **What stays the same:** `external_id` is still returned only by `memory_get` with `include: ["references"]`.

## Decisions (maintainer, 2026-12-17)

- **Recall shape:** one table per response (option B in #54), not a label on each claim.
- **Budget:** the table counts against recall's token budget, so the cap stays hard.

## Not changed

`memory_why` describes a record's lineage (evidence, quote, client), not what it cites. References stay with `memory_get`.

## Capabilities

### Modified Capabilities
- `recall`: references in the review item and in the response table.
- `tool-contract`: the descriptions.

## Impact

- Code: `core/recall.py`.
- Schemas: `schemas/tools.v1.json` (descriptions only).
- Docs: `CHANGELOG.md`, `SPEC.md`.
