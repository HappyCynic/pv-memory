# Design: add-entity-aliases

## Context

Canonicalization maps a claim's subject to an entity id (a slug). The candidates are the subjects of existing claims. With the cross-encoder, a near-miss name above the threshold is merged into the existing entity, and nothing records that it happened. The decision here (maintainer, 2026-12-17) is that the model may only propose. The user's alias list decides, and approval combines the two names' facts through the existing deterministic currency rule.

## Decisions

### Entity records, read by location
- **Which notes:** the obsidian codec reads any `.md` note under `10-semantic/entities/` whose front matter has no `type`, or has `type: entity`, as an `entity` record. README notes are skipped, as in the inbox.
- **Fields:**
  - `id`: the file's stem;
  - `kind`: the first folder below `entities/` (`people`, `orgs` and so on), or none at the root;
  - `name`: the front matter's `name`, else the stem;
  - `aliases`: the front matter's `aliases`, Obsidian's own property, so a link by an alias resolves in Obsidian.
- **What pv-memory writes:** `encode` writes no `type`, `id` or `kind` for an entity, because location derives them, as for inbox notes. `MACHINE_OWNED["entity"] = {"aliases"}`; everything else, and the body, is the user's.
- **The schema:** only `id` and `type` are required, so no existing hub note becomes unusable.

### Alias map
`canonical.alias_map(entities)` maps `entity_id(alias)` to the entity's id, for every alias of every entity, and each entity's own id to itself. When two entities claim one alias, the lower id wins, deterministically. The map is built from the index on each call; entity notes are few.

### Canonicalization
`canonicalize` gains the alias map, and `Key` gains `proposed: str | None`. In order:
1. **The normalized subject is an alias:** that entity. Exact, no model.
2. **The normalized subject is already an entity:** that entity. Exact, no model.
3. **The canonicalizer chose another existing entity:** keep the normalized subject, and set `proposed` to the chosen entity.
4. **Otherwise:** a new entity, as today.

Predicates are mapped as before.

### Proposals
`_claim` files an `alias_proposal` when `key.proposed` is set, unless the index already holds a proposal for the same (`alias`, `entity`) pair that is pending or rejected. A dictionary on `_Call` prevents two in one call. The record:

| Field | Value |
|---|---|
| `id` | `als-<ULID>` |
| `alias` | the new entity id |
| `alias_name` | the subject as the client wrote it |
| `entity` | the existing entity id |
| `claim` | the id of the claim that raised it |
| `requested_at`, `requested_by` | when, and which client |
| `review` | `pending` |
| `sensitivity` | the claim's label |

The file is `10-semantic/_aliases/<id>.md`. The claim's receipt gains `alias_proposal` and a message saying the user will be asked whether the two are one.

### Review and verdict
- **Review item:**
  - `kind: alias`, ordered after inbox notes;
  - `statement`: "Is <alias> the same as <entity>?";
  - the extra fields `alias`, `entity`, and `claims` (the readable claims whose subject is the alias, each with id and statement);
  - verdicts approve, reject, skip;
  - `rev`: `content_rev(approvable_text(record))`, as for pin requests.
- **Approve,** with the alias map built as if the alias were approved:
  1. **The entity note:** if an entity record exists, edit `aliases` to add `alias_name` (falling back to the alias id). If none exists, create `{id, type: entity, name: <title-cased slug>, aliases: [alias_name], sensitivity: the proposal's label}`, filed at `10-semantic/entities/<id>.md`.
  2. **Duplicates:** for each pair of current, non-held claims, one under the alias and one under the entity, with the same predicate and the same `value_key`, the newer (by `valid_from`, then `recorded_at`) gets `merged_into` the older.
  3. **Supersession:** for each one-value predicate, sort the remaining current claims of both subjects with `supersession.resolve`. Each claim that the result closes, and that has no `superseded_by` yet, gets `superseded_by` and `valid_to`.
  4. **The proposal** gets `review: approve`.
- **Reject:** the proposal gets `review: reject`; nothing else changes.

### Reads
- **`recall._windows`** groups versions by the alias map's entity, not the raw subject, so currency combines the two names at read time. That covers the window between approval and flush, and any alias the user adds by hand in Obsidian.
- **A claim with `merged_into`** gets the window `(start, start)`. It drops out of current and as-of recall and stays reachable in historical mode and by `memory_get`, as the design says ("the old record gets merged_into and stays"). It no longer counts as a version in currency.
- **Words:** a claim written under an alias is also found by its entity's name, so after approval a question about John Doe finds the Jon Doe facts.
- **`writes._current`** compares the resolved entity, so a new claim about John Doe supersedes a current Jon Doe claim once the alias exists.

### Contract and schema
- **`tools.v1.json`:** `alias` added to `memory_review`'s `kinds` enum, and the review description names it.
- **`records.schema.json`:**
  - `entity` (required `id`, `type`);
  - `alias_proposal` (required `id`, `type`, `alias`, `entity`, `review`);
  - `RECORD_DEFS` and the codec's folders gain both.

### ADR-019
Consequences are updated: a canonicalizer's choice of a different existing entity is a proposal for the user and never a merge. The 3-in-17 wrong merges become 3 extra review questions.

## Risks

- **An alias the user adds by hand** in Obsidian combines currency at once, at read time, without writing supersession fields. Recall is still right, because windows are computed. The stored fields catch up on the next write or approval for that entity.
- **Two notes claiming one alias** resolve deterministically, by the lower id. A vault-check finding for this is left for later.
