# Proposal: add-drafted-inbox-notes

Implements [#42](https://github.com/HappyCynic/pv-memory/issues/42).

## Why

The inbox is the right review queue for candidate facts that a client drafts from documents or meeting transcripts, but today it cannot tell a note the user typed from one a client wrote, and the user's verdict does not govern the claims recorded from a note:

1. Trust is decided by location, not authorship: any quote found in a pending note becomes `user-stated`, `first-party`.
2. Claims are live before the verdict, and `reject` does not retract them; both verdicts only set `ingested: true`.
3. No lineage: a claim does not record which note it came from, and `evidence` accepts only `ep-` ids.
4. A client that drafts candidates has nowhere to put them; only the user can create a note.

Claims are never rewritten in place, so anything loaded before this lands keeps no link to its note and records machine-drafted lines as the user's own statements. This blocks loading meeting notes and transcripts.

## What Changes

- **New tool `memory_draft_note`** (additive within tools v1): a client whose scope's `may_write` includes the new kind `inbox_draft` files a note in the core store's inbox. The note carries `drafted_by`, `source_kind` and an optional `about`. No claim is created. The user edits the note in the notes app like any other.
- **Authorship is a field.** `inbox_note` gains `drafted_by` (absent means the user wrote it), `about` and `source_kind`. A note the user pastes from a tool can carry the same front matter; the vault template's inbox README shows how.
- **Drafted notes yield held claims.** A new rules-engine check, `user_authored`, warns when a `user_inbox` quote is found only in drafted notes, and routing holds the claim for the note's verdict. It is stored with `attribution: derived`, `trust: client-inferred` and `ratification: pending`, and is never recalled. The quoted words go in `note_quote`, never in `user_quote`, because they are not the user's.
- **The note's verdict settles its claims.** `approve` ratifies each held claim whose quote is still in the approved note: ratification cleared, trust raised to `first-party`, attribution stays `derived`, `verdict_rev` set to the note revision approved. A claim whose quote the user removed or rewrote is rejected. `reject` rejects every claim citing the note, drafted or not, and undoes any supersession those claims made.
- **Lineage for every inbox claim.** `evidence` accepts `inb-` ids, and every `user_inbox` claim cites its note. `memory_why` shows the note, and `memory_review` lists with an inbox item the claims recorded from it so far.
- **Stable note ids.** The note's id is pinned in its front matter: by the flusher, when a note is drafted or first cited. A moved note keeps its lineage. A note's review revision covers its body and the fields the user owns, so pinning the id does not make a shown revision stale.
- **Settled notes leave the inbox.** When the user approves or rejects a note, the flusher moves it to `_inbox/_settled/<year>/` in the same changeset, so the inbox holds only open notes. The note stays in the store as the evidence its claims cite. A note moved within the store (by the user or by pv-memory) is read as changed, not deleted.
- Held claims that cite a note are settled by the note's verdict. They are not listed as separate `override` items.
- Generated instructions tell clients that may draft how to use `memory_draft_note`, and that an edited note's changed lines must be recorded again before asking for the verdict.

## Placement and decisions

- Phase 2 follow-up. **Depends on `add-client-integrations` being archived**, because that change creates the `inbox` capability this one modifies. Its remaining task (4.2) is a user step.
- Touches the tool contract and frozen schemas, additively: the new tool, optional fields on `memory_review` inbox items, `inbox_draft` in `may_write` (config schema), `drafted_by`/`about`/`source_kind` on `inbox_note`, `inb-` ids in claim `evidence`, and `note_quote` on semantic claims. The maintainer approved the additive changes on 2026-12-16; `note_quote` was added in design that day to keep drafted words out of `user_quote` as the maintainer directed.
- Decided by the maintainer on 2026-12-16:
  - Drafts arrive through a new tool, not only by pasting.
  - Approved drafted claims are `attribution: derived`, `trust: first-party`, following how ratified inferences work today; `user-edited` stays unused.
  - The note's words are not stored as `user_quote`; lineage is the note id in `evidence` plus `verdict_rev`.
  - Note ids are pinned in front matter.
  - Settled notes, approved or rejected, move to an archive (`_inbox/_settled/<year>/`), as part of this change (added during implementation).
- Not in scope: entity aliases (#45), references to calendar events (#43), reported statements (#44).

## Capabilities

### Modified Capabilities
- `inbox`: drafted notes, authorship, settling claims by the note's verdict, pinned ids, review revision.
- `write-path`: routing of claims quoting drafted notes; lineage on inbox claims; the draft tool's gate.
- `recall`: review items for inbox notes list their claims; held note claims are not separate override items; lineage shows the note.
- `records`: `inbox_note` and claim fields.
- `tool-contract`: `memory_draft_note`.
- `storage-port`: pv-memory may also set an inbox note's `id`; settled notes are archived; moves are not deletions.
- `instructions`: the drafting step for clients allowed to draft.

## Impact

- Code:
  - `core/rules.py`: the `user_authored` check.
  - `core/routing.py`: the WARN routes to HELD.
  - `core/writes.py`: note lineage, `note_quote`, id pinning, and the draft write.
  - `core/verdicts.py`: settling claims from the note's verdict.
  - `core/recall.py`: review items and `why`.
  - `core/instructions.py`.
  - `adapters/mcp_server.py`: the thin tool.
  - The obsidian codec: preserve a pinned id, and the location of drafted notes.
  - The obsidian store: pin the id on any edit to a note, archive settled notes, remove paths in git and encrypted commits, and treat moves as moves.
- Schemas:
  - `schemas/tools.v1.json`
  - `schemas/records.schema.json`
  - `schemas/config.schema.json`
- Template: `vault-templates/mem-core/_inbox/README.md`.
- Docs: `docs/clients.md` (drafting from documents), the design doc's Write path and inbox sections, `CHANGELOG.md`.
