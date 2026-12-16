# Design: add-drafted-inbox-notes

## Context

The inbox (`add-client-integrations`) turns notes the user writes into first-party claims through a write-capable client and the user's review. It decides trust by where a quote is found, records claims before the verdict, and settles a note by setting `ingested: true` whatever the verdict. This change makes authorship a field and makes the note's verdict govern its claims, so a client can draft candidates from documents and transcripts without them becoming the user's statements.

## Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant S as pv-memory
    participant U as User (notes app / review)
    C->>S: memory_draft_note(body, about, source_kind)
    S-->>C: inb-… (pending_commit)
    C->>S: memory_remember(user_inbox, quote from note) ×n
    S-->>C: held for the note's verdict
    U->>U: edits the note (optional)
    C->>S: memory_remember again for changed lines
    C->>S: memory_review(kinds: [inbox])
    S-->>C: note + rev + claims recorded so far
    U->>C: "approve"
    C->>S: memory_verdict(inb-…, rev, approve)
    S-->>C: claims still quoted ratified; the rest rejected
```

## Decisions

### Authorship and the gate (core/rules.py, core/routing.py)

- `writes._in_pending_note` becomes `_quoting_notes`. It returns the ids of the pending notes the client can read that contain the quote, and whether each one is drafted.
- `inbox_quote_found` passes when the list is not empty, as now.
- New check `user_authored`, in the closed vocabulary:
  - It applies to `user_inbox` items only.
  - It WARNs when every quoting note carries `drafted_by`, and passes otherwise. A user-written note that contains the quote wins, because those words are the user's.
- Routing sends a `user_authored` WARN to `Route.HELD`. It sits after quarantine and before the existing override branch: a third-party source or an instruction pattern still quarantines.

### Claim fields (core/writes.py::_claim)

- Every `user_inbox` claim gets `evidence: [inb-…]`, listing each quoting note.
- A drafted (held) claim:
  - `attribution: derived`, `trust: client-inferred`, `ratification: pending`.
  - `note_quote` holds the quote. There is no `user_quote` and no `override_reason`.
- A claim from a user-written note keeps `user_quote`, `user-stated` and `first-party`, as now, and gains the evidence.
- Held claims do not supersede at write time, as now.

### Settling (core/verdicts.py, kind `inbox`)

Claims citing a note are found through the index: semantic records whose `evidence` contains the note id.

- **approve:** for each citing claim that is not rejected:
  - If its quote (`note_quote`, else `user_quote`) is no longer in the approved body, mark it `ratification: rejected` and undo its supersessions.
  - Otherwise, if it is pending: clear `ratification`, set `trust: first-party` and `verdict_rev: <rev>`, and write the supersede fields on the current cardinality-one claims it replaces, exactly as `_claim` does for a live write.
  - Otherwise leave it unchanged.
  - Then set `ingested: true` on the note.
- **reject:** every citing claim gets `ratification: rejected` and its supersessions undone. The note gets `ingested: true`.
- **Undoing a supersession** clears `superseded_by` and `valid_to` on each record whose `superseded_by` is the rejected claim. Recall's windows already exclude held and rejected claims, so this only repairs the stored fields that `memory_why` shows.
- All edits go through the write-ahead log as one verdict.

### Pinned ids and the review revision (codec, verdicts, recall)

- **Codec:** `decode_at` keeps a valid `inb-` id found in the front matter. Otherwise it derives one from the path, as now.
- **Pinning:** the flusher skips an edit whose value the record already holds, and a decoded note always carries an id (derived until pinned), so an edit that only sets `id` would never be written. Instead, the first claim citing a note that has no `ingested` field logs `ingested: false`, and the obsidian store writes the note's `id` into its front matter on every edit it makes to an inbox note. `memory_draft_note` writes the id from the start.
- **Review revision:** `content_rev` over the body plus the user-owned fields (`sensitivity`, `drafted_by`, `about`, `source_kind`). It leaves out `id` and `ingested`. `memory_review` and `memory_verdict` both use it. Pinning the id therefore never makes a revision the user saw stale, while any edit to the text still does.

### Drafting (core/writes.py, adapters, flusher, codec)

- **Input:** `memory_draft_note(client, handle?, client_ref, body, source_kind, about?, sensitivity?)`.
  - `source_kind` is one of `document`, `tool_output`, `email`, `web`, `other_person`, `transcript`.
  - Body is limited to 20,000 characters.
  - `client_ref` makes it idempotent, as for `memory_remember`.
- **Gate (rules engine):**
  - `scope_allows`: `inbox_draft` must be in `may_write`.
  - `no_secret` and `schema_valid`.
  - `label_defined`, and the label must be one the client reads.
  - Instruction patterns are not refused here. The note is only a candidate, and a claim quoting such a line is still quarantined by `no_instruction_pattern` on the write path.
- **Record:** `inbox_note` with `id: inb-<16 random hex>`, `drafted_by: <client>`, `source_kind`, `about`, `sensitivity` and `body`.
- **Location:** the codec places a new inbox note at `_inbox/<id>.md`. Core never builds paths.

### Archiving settled notes (obsidian store)

- When an edit sets `ingested: true` on a note outside `_inbox/_settled/`, the store writes the edited note to `_inbox/_settled/<year>/<file name>` (adding the id to the name if that file exists) and removes the old path in the same changeset.
- Git mode stages the removal with the written paths. Encrypted mode removes the old encrypted path's index entry (mode 0 through `update-index --index-info`, since the bare clone has no work tree) and drops it from the manifest.
- A note created already settled (drafted and settled before one flush) is written straight to the archive.
- Change detection, in every sync mode, drops a deletion when the same id arrives at another path in the same batch, so a move is never read as a deletion. This also covers notes the user moves by hand.
- Core stays backend-neutral: it only sets `ingested`. Where settled notes go is the backend's decision.

### Review and lineage (core/recall.py)

- **Inbox items** add the optional fields `drafted_by`, `about`, `source_kind` and `claims`. Each entry in `claims` is `{id, statement, status}`, with status one of:
  - `held`;
  - `live`;
  - `rejected`;
  - `no_longer_in_note`: computed against the current body, so the user sees before approving which claims an approval would reject.
- **Override items:** a held claim whose evidence names a pending inbox note is left out of them, because the note's verdict settles it.
- **`why`:**
  - Each `inb-` evidence id resolves to `{note, about, drafted_by, ingested}`.
  - The quote is reported as `note_quote` when the claim has one.
  - `user_quote` is marked unknown with the reason "drafted by <client>; the user approved the note".

## Risks

- **Clutter from edits:** a user edit after claims are recorded makes those claims `no_longer_in_note`. The instructions tell clients to record the changed lines again before asking for the verdict, and the review shows the status.
- **Several matching notes:** a quote found in both a drafted note and a user note is treated as the user's. The claim's evidence lists both notes, so lineage stays honest.
- **Hand-set ids:** a user could copy a pinned `id` into a second note by hand. The vault check reports duplicate ids, as it does for other records.

## Out of scope

Aliases (#45), references (#43), reported statements (#44), and supersession on ratifying a held client inference (an existing gap, left as it is).
