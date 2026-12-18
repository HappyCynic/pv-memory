# End-to-end results (task 7.2)

Run on 2026-12-18 by the maintainer against their own deployment, on v0.6.1 with the server on the `-fastembed` image (`PV_MEMORY_CANONICALIZER=cross_encoder`, threshold 0.9). The names and facts are left out of this record; the examples below are synthetic.

## What happened

| Step | Result |
| --- | --- |
| A fact under a short form of an existing entity's name ("Jane Doe" exists; "Janie Doe" written) | Receipt carried `alias_proposal` and the "may be the same as" message |
| A fact under the first name alone ("Jane") | Receipt carried `alias_proposal` |
| `memory_review` | Two `alias` items, each listing the fact recorded under the variant |
| Approve the short form | Receipt created the entity; recall for the full name returns the fact written under the short form; after flush and sync the entity note lists the short form under `aliases` |
| Reject the first name alone | Nothing changed; a second fact under the first name raised no new question |
| Pending writes as candidates | A proposal was raised against an entity whose only claim was still `pending_commit` |

## Findings

- **The cross-encoder scores the two directions differently.** For the test's real pair, a short form checked against the full name scored 0.98, but the full name checked against the short form scored 0.65, so it becomes a new entity with no question. Whether the user is asked depends on which form was written first. Not fixed here; filed as [#70](https://github.com/HappyCynic/pv-memory/issues/70) (score both directions).
- **One-letter misspellings and dissimilar nicknames rarely reach 0.9** (for example "Jon Doe" against `john-doe`: 0.840; "Bob" against "Robert": 0.612). They become new entities, as ADR-019's cautious threshold intends; an alias added by hand in the entity note joins them at read time.
- **Recall does not show a fact's subject,** so a client cannot see that a fact written under an alias now counts as the entity's; it sees only that the fact is returned for the entity's name.
- **Facts left under a rejected variant cannot be removed yet;** `memory_forget` arrives with Phase 3.
