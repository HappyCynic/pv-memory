# Proposal: add-entity-aliases

Implements [#45](https://github.com/HappyCynic/pv-memory/issues/45).

## Why

`writes._candidates` builds the canonicalizer's candidates from the subjects of existing claims. There is no entity record: the template's `10-semantic/entities/{people,orgs,places,projects}` hub notes are not records, and nothing reads them. As a result:
- **With exact matching,** "Jon Doe" and "John Doe" stay two entities for good.
- **With the default cross-encoder (ADR-019),** a near-miss name merges silently. ADR-019 recorded 3 of 17 near-miss names merged wrongly at threshold 0.9.
- **The user has no place to say "these spellings are one person".** Transcription tools produce exactly this; one person appeared under three spellings in the trial.

## What Changes

- **Entity hubs become records.** A note under `10-semantic/entities/**` is an `entity` record:
  - `id`: its slug;
  - `kind`: its folder;
  - `name`;
  - `aliases`: Obsidian's own front-matter property, so links by an alias resolve in Obsidian too.
  
  The user owns the note. pv-memory adds to `aliases` only on the user's approval.
- **Aliases match exactly, without a model.** A claim whose normalized subject is an entity's alias attaches to that entity.
- **A model proposes and never merges.** When the canonicalizer picks an existing entity that neither the normalized subject nor an alias matches:
  - the claim is stored under its own normalized subject;
  - an `alias` review item is filed: "Is jon-doe the same as john-doe?".
  
  A pair the user rejected is never asked again, and a pair already pending is not filed twice.
- **Approval joins the names.** The alias is added to the entity's note, which is created if missing. Facts keep the subject they were written with, and the alias decides which entity they belong to. Approval then:
  - **recomputes currency** across the combined set with the existing rule (latest `valid_from`, ties on `recorded_at`), for recall and for every later write;
  - **writes the resulting `superseded_by` and `valid_to`** on the claims a newer one closes, the same machine-owned fields a normal write sets;
  - **marks exact duplicates:** when both names carry the same predicate with the same value, the newer claim gets `merged_into` the older one, and recall shows the older one only;
  - **leaves many-value facts alone:** both sets are kept and appear together.
- **Rejection keeps the names apart** and records the pair on the review item.
- **ADR-019 changes:** a score above the threshold proposes a merge and never performs one. The maintainer decided this on 2026-12-17.

## Decisions (maintainer, 2026-12-17)

- Near-miss: store under the name as written, and ask.
- Approval: add the alias, recompute currency across the combined set, write the resulting supersession fields, mark exact duplicates `merged_into`, and leave many-value facts alone.
- Alias home: the person's note.
- Contract: approved. It adds the review kind `alias` (verdicts approve, reject, skip) and the `entity` and `alias_proposal` record types. All of it is additive.

## Choices made here (conventional)

- **Alias proposals are records** (`alias_proposal`, id `als-…`) in `10-semantic/_aliases/`, like pin requests. Rejected ones stay, so the pair is remembered.
- **A note created on approval** goes in `10-semantic/entities/<slug>.md`, because the kind is unknown. The user may move it into a kind folder; the id is its slug either way.
- **Labels:**
  - A proposal carries the label of the claim that raised it.
  - A created entity note carries the proposal's label.
  - An entity note without a label reads as the default, as other records do.
- **Predicates are out of scope.** The canonicalizer still maps predicates as it does today; #45 is about entities.
- "Speaker 2" resolution stays out of scope, as in #45.

## Capabilities

### Modified Capabilities
- `write-path`: alias matching, near-miss proposals, the alias verdict.
- `recall`: currency across aliases, `merged_into` excluded, alias review items.
- `records`: the `entity` and `alias_proposal` record types.
- `tool-contract`: the `alias` review kind.
- `storage-port`: the entity collection and the machine-owned `aliases`.

## Impact

- **Code:**
  - `core/canonical.py`: aliases in the candidates and the near-miss outcome.
  - `core/writes.py`: candidates, alias proposals, alias-aware currency.
  - `core/recall.py`: windows by entity, `merged_into`, review items.
  - `core/verdicts.py`: the alias verdict.
  - `core/types.py`, `core/records.py`.
  - The obsidian codec and store: the entity folder, the proposal folder, creating a note.
  - `storage/port.py`: `MACHINE_OWNED`.
- **Schemas:**
  - `schemas/records.schema.json`: `entity`, `alias_proposal`.
  - `schemas/tools.v1.json`: the `alias` kind in `memory_review`.
- **Docs:**
  - ADR-019;
  - the design doc (Canonicalize, Entity hubs);
  - the mem-core template's entity README;
  - `CHANGELOG.md`.
