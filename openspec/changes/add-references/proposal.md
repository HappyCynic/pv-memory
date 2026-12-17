# Proposal: add-references

Implements [#43](https://github.com/HappyCynic/pv-memory/issues/43).

## Why

The Reference type is designed and half-present. `records.schema.json` defines it, `30-references/` has a folder per domain, the codec maps the type to that folder, and `MACHINE_OWNED` has an entry. But nothing creates one:

- A blocked predicate returns an authority hint and stops. The design's "pv-memory may create a Reference instead" is not implemented.
- No tool input carries a master's id.
- So a claim such as "Jane Doe is the product lead for Acme Corp's roadmap" cannot point at the meeting where the user learned it.
- The Phase 3 reference validator has nothing to validate.

## What Changes

- **Claims can cite references.** `memory_remember` claims gain an optional `references` array, with items `{domain, external_id, label}` (at most 10 per claim).
  - The server reuses a Reference the client can read with the same `domain` and `external_id`. Otherwise it creates a `ref-…` record with:
    - `authority` set to the domain's master;
    - `status: ok`;
    - `gist_ttl_days` from the domain when it sets one;
    - the claim's sensitivity label.
  - The stored item carries `references: [ref-…]`, and the receipt lists them.
- **One new rule, `references_allowed`, in the write gate.** A cited domain must:
  - be one of the client's domains (`Registry.for_client`, from #38);
  - list `reference` in `memory_may_store`.
  - The client's `may_write` must also include `reference`.
  - Otherwise the item is refused, naming the domains the client may cite.
- **Drafted notes carry references.** `memory_draft_note` takes the same optional `references`. They are gated by the same rule and created with the note's label, and the note records `references: [ref-…]`. A claim recorded from that note inherits them, together with any it cites itself.
- **`memory_get` with `include: ["references"]`** returns each cited Reference's `id`, `domain`, `authority`, `label`, `external_id` and `status`. A Reference outside the client's read labels returns only `{id, found: false}`.
  - `external_id` is returned only there. Recall returns a claim's reference ids, and a Reference record's label as its statement, but never `external_id`.
- **The blocked-predicate hint teaches the alternative.** When the blocking domain allows references and the client may write them, the hint's action adds that the client can store the user's statement under another predicate and cite the master's record in `references`.
- **Storage:** Reference files are written under `30-references/<domain>/` (a domain name that is not a plain slug, or encrypted mode, uses `30-references/` with the id as the file name).

## Placement and decisions

- This follows `scope-authorities-by-client` (#38, archived 2026-12-16), whose `for_client` it uses.
- The maintainer approved these on 2026-12-16:
  - the contract additions;
  - doing #38 first;
  - `memory_draft_note` taking `references`, with claims from the note inheriting them.
- Choices made here, all conventional:
  - **No cross-label reuse.** A claim reuses only a Reference the client can read. Otherwise a new one is created, so reuse never reveals a record the client may not see.
  - **Items that keep references:** semantic claims (stored or held), quarantine items and pin requests, as attachments do. A refused item, or one answered with an authority hint, creates none.
  - **Secrets:** `label` and `external_id` go through the secret scrubber like the rest of the item.
  - **The note's revision:** a note's `references` count in its review revision (`inbox_rev`), because the user sees and may edit them.
- No `gist` is written by clients. The Phase 3 validator fills it.

## Capabilities

### Modified Capabilities
- `write-path`: references on claims, the `references_allowed` rule.
- `recall`: `memory_get` includes references, and recall never returns `external_id`.
- `inbox`: drafted notes carry references, and their claims inherit them.
- `authority`: the blocked-write hint names the reference alternative.
- `tool-contract`: optional `references` inputs and the `include` value.
- `records`: `references` on claims, quarantine items, pin requests and inbox notes.

## Impact

- **Code:**
  - `core/rules.py`: the new check.
  - `core/writes.py`: references on claims and drafts.
  - `core/recall.py`: `get` and `compact`.
  - `core/authority.py`: the hint.
  - `core/approvals.py`: `INBOX_USER_FIELDS`.
  - The obsidian codec: the reference path.
  - `adapters/mcp_server.py`: the `memory_draft_note` argument.
- **Schemas:**
  - `schemas/tools.v1.json`: optional fields and an enum value only.
  - `schemas/records.schema.json`: additive.
- **Docs:**
  - the design doc's Authority and Write path sections;
  - `docs/clients.md`;
  - the `pv-memory-protocol` skill;
  - `CHANGELOG.md`.
