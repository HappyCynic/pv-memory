# Proposal: scope-authorities-by-client

Implements [#38](https://github.com/HappyCynic/pv-memory/issues/38) and [#39](https://github.com/HappyCynic/pv-memory/issues/39).

## Why

A deployment with a work account and a personal account needs two masters for one kind of data, such as `calendar` (personal server) and `calendar-work` (work server). The registry accepts this, but it is treated as global:

- **A blocked write names the wrong master.** `writes._authority` takes the first domain that blocks the predicate, by name. So a work client writing `event_time` is told to call the personal server.
- **Every client's context summary lists every domain,** including domains whose own notes say that client cannot reach them.
- **Every client's generated instructions list every domain.** This spends the 1,500-character budget on masters the client cannot use. Three of the maintainer's clients are over budget today.
- **Recall hints are returned for every matching domain,** so a "meeting" query returns hints for both calendars.

Separately, a domain's `notes` reach a client only when the domain has no read tools (#39). Fallback guidance, such as "for other colleagues, look up the company directory", is accepted in the config and then never read.

## What Changes

- **New optional `clients` list on an authority domain** (`config.schema.json`, additive). An absent list means every client, so existing configs are unchanged. A proposal that names a client the scopes config does not define is refused under `config_invalid`.
- **`Registry.for_client(client)`** returns the domains that name the client or name no clients. It is used for:
  - recall's authority hints;
  - the `memory_context` summary;
  - the hint on a blocked write;
  - the generated instructions' authority line.
- **Blocking stays global.** A predicate blocked by any domain is never stored, whoever writes it, because domain masters own their data. The hint comes from the client's own domains, with one hint per domain when more than one blocks the predicate (`authority` keeps the first hint, and `authorities` lists them all). When none of the client's domains block it, the hint falls back to the domains that do.
- **Notes reach clients (#39).** A domain's `notes` are added to its hint's action and to its context summary entry, whether or not the domain has read tools.

## Placement and decisions

- A follow-up to `add-recall-and-authority`, ahead of `add-references` (#43). #43 checks that a cited domain is one the client can reach, so it depends on this change.
- Scoping is by client name, not by label: whether a master is reachable is a property of the connection, and `scopes/clients` already names clients. This is the recommendation in #38; the maintainer chose to do #38 before #43 on 2026-12-16.
- No tool-contract change. The config schema gains one optional field, and the blocked-write receipt gains an optional `authorities` list.

## Capabilities

### Modified Capabilities
- `authority`: client-scoped domains, hints on blocked writes, notes in hints and summaries.
- `instructions`: the authority line lists only the client's domains.
- `configuration`: a domain's `clients` must name configured clients.

## Impact

- Code:
  - `core/authority.py`: `clients`, `for_client`, and notes in hints and the summary.
  - `core/recall.py`: hints and the summary.
  - `core/writes.py`: `_authority`.
  - `core/instructions.py`: the authority line.
  - `core/configuration.py`: the cross-check.
- Schemas: `schemas/config.schema.json`.
- Template: an example `clients` entry, commented, in `_system/authorities.md`.
- Docs: the design doc's Authority section, `CHANGELOG.md`.
