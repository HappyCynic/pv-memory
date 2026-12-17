# Design: add-references

## Context

A Reference is a pointer to a record another server masters: the master's name, the master's own id, a label, and a status. The record type, its folder and its schema exist. What is missing is a way for a client to name the master's record when it writes, and a rule that decides when it may.

## Decisions

### Cite on the item, not with a separate tool
References are cited on the item that needs them, as `attachments` are. A separate `memory_reference` tool would leave a Reference no claim points at, and would need a second call for every claim. (Considered in #43 and set aside there.)

### One check in the closed vocabulary
`references_allowed` joins the write gate after `attachments_exist`, and the draft gate after `scope_allows`. Its context:
- `references`: the cited domains;
- `reference_domains`: the client's domains (`Registry.for_client`) that list `reference` in `memory_may_store`;
- `may_write`.

It blocks:
- when `may_write` lacks `reference` (reason `scope`);
- when a cited domain is not in `reference_domains` (reason: the domains, comma-separated).

The refusal lists `reference_domains` as what is allowed. A check here, rather than a filter in `writes.py`, keeps the one-rules-engine invariant.

`not_mastered` still runs first. An item whose predicate is mastered is answered with an authority hint and creates no Reference, even if it cites one.

### Reuse, scoped to what the client can read
A Reference is identified by `(domain, external_id)`.
- The writer looks for an index row of type `reference` with that pair, labelled within the client's read labels, pending ones included. It reuses the first it finds.
- Within one call, a dictionary keyed by the pair stops two items creating two records.
- A Reference the client cannot read is never reused. That would tell the client it exists, and would cite a record the client cannot read back.

### What a new Reference holds
| Field | Value |
|---|---|
| `id` | `ref-<ULID>` |
| `domain`, `external_id`, `label` | from the input |
| `authority` | the domain's `master` |
| `status` | `ok` |
| `gist_ttl_days` | the domain's `gist_ttl_days`, when set |
| `sensitivity` | the citing item's label (the note's, for a draft) |

No gist is written. The Phase 3 validator fetches it.

### Which items keep references
- Semantic claims, stored or held, keep them.
- Quarantine items keep them too: an `email` item citing its message is exactly the evidence a reviewer needs.
- Pin requests keep them, for symmetry.
- A refused item, or one answered with a hint, creates no Reference. Its references are never logged.

The Reference operations are logged in the same write-ahead log entry as the item, before it, so the flusher writes them in one changeset.

### Drafted notes and inheritance
`draft_note` creates the note's References in the same way and stores `references: [ref-…]` on the note. In `_claim`, when a `user_inbox` claim is recorded from pending notes, the claim's `references` are the union of its own and those of every note its quote came from. The claim's own come first, with no duplicates. This matches how `evidence` already takes the note ids.

A note's `references` are a user-visible field: the user may delete a line. So `references` joins `INBOX_USER_FIELDS`. A note without them hashes exactly as before, so no existing approval lapses. Claims recorded before such an edit keep what they inherited. As with body edits, the client records the line again.

### Reads
- **`memory_get`, `include: ["references"]`:** for each id on the record, the Reference's `id`, `domain`, `authority`, `label`, `external_id` and `status`. When the Reference is missing or outside the client's read labels, only `{id, found: false}`, as for attachments.
- **`compact` (recall, search, context, get's item):** adds the claim's `references` ids. A Reference record's statement is already its label (`records.statement_of`), and `compact` never copies other fields, so `external_id` cannot reach recall. A test pins this.

### Hint
`hint(domain)` gains an optional `may_reference` argument. When it is true and the domain stores `reference`, the action gets: "To keep the context, store the user's statement under another predicate and cite the record in references (domain <name>, its id in <master>)."
- `_authority` passes `may_reference` from the client's scope.
- Recall hints don't pass it. They answer a question, not a write.

### Storage path
`codec.file_path` places a Reference at `30-references/<domain>/<id>.md` when the domain matches `^[a-z0-9][a-z0-9_-]*$`. Otherwise, or in encrypted mode (where file and folder names are recoverable), it goes at `30-references/<id>.md`. Decoding reads `type` from the front matter, so both places decode the same.

## Risks

- **A claim that only corroborates** an existing current claim writes nothing new, so references cited on it are not kept. Claims are never rewritten in place, so they are not added to the existing claim. The receipt says `corroborated`, and the client can log an episode citing the record if it matters.

- **Opaque master ids can be long.** `external_id` has no length limit beyond the call's own, and it stays out of recall's token budget because recall never returns it.
- **A domain renamed in the registry** leaves its References naming the old domain. The Phase 3 validator reports them; this change does not handle it.
