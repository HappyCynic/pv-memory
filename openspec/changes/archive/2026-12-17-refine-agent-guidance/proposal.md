# Proposal: refine-agent-guidance

Implements [#29](https://github.com/HappyCynic/pv-memory/issues/29), [#31](https://github.com/HappyCynic/pv-memory/issues/31), [#40](https://github.com/HappyCynic/pv-memory/issues/40), [#41](https://github.com/HappyCynic/pv-memory/issues/41) and [#57](https://github.com/HappyCynic/pv-memory/issues/57). It is bundled for release v0.5.0 (maintainer, 2026-12-17).

## Why

Each of these makes an agent, or the user, act on text pv-memory wrote, and the text is wrong or unhelpful:

- **#29:** a configuration proposal with two relabels into one target label lists every record under both operations. The user approves from that text.
- **#31:** `memory_supersede` builds the new statement by replacing the old value inside the old sentence. When the sentence paraphrases the value, it falls back to a machine-joined line ("jane doe trip shanghai seoul flight not on the July 10 flight"), which clients then recall verbatim.
- **#40:** an unknown configuration key is refused accurately but without the shape. Adding an authority took three calls.
- **#41:** a client that used the wrong name is refused with the right names in `allowed`, but told not to use them, even when the token allows exactly one name.
- **#57:** generated instructions exceed the 1,500-character budget for clients with many domains, so no pinned constraint fits.

## What Changes

- **#29:** the review statement lists each relabel operation's own records. The ids are collected per operation; the per-target map that applies the change is unchanged.
- **#31:** `memory_supersede` gains an optional `statement`, the corrected sentence written by the client. It goes through the write gate like any claim's statement. Without it, the current replace and fallback stay. The maintainer approved this additive contract change on 2026-12-17.
- **#40:** a refusal for an unknown key suggests a corrected path when one can be found:
  - a configuration name found later in the key ("authority/authorities/x" → "authorities/domains/x");
  - or the single map a configuration holds ("authorities/x" → "authorities/domains/x").
  
  Otherwise it gives one example key for the configuration. The onboarding guide gains one example operation per configuration.
- **#41:** when the token allows exactly one client, the refusal says to use that name. When it allows several, it says to ask the user which one, and not to guess. The check itself is unchanged.
- **#57:** the fixed wording is tightened and keeps every rule, and the authority line is made compact. A client allowed every write kind, against twelve domains across four masters, fits with room for a 100-character pin.

## Capabilities

### Modified Capabilities
- `configuration`: the relabel statement and the key suggestions.
- `access`: the token refusal's instruction.
- `write-path`: the supersede statement.
- `instructions`: the budget.
- `tool-contract`: the optional `statement` on `memory_supersede`.

## Impact

- **Code:**
  - `core/configuration.py`;
  - `core/records.py` (`config_key_problem`);
  - `core/onboarding.py`;
  - `core/identity.py`;
  - `core/writes.py` (`supersede`);
  - `core/instructions.py`;
  - `adapters/mcp_server.py`.
- **Schema:** `schemas/tools.v1.json` gets one optional input.
- **Docs:**
  - `docs/clients.md`, a line on the first refused call;
  - `CHANGELOG.md`.
- **Users:** every client's instructions revision changes, so the user re-pastes each client's instructions once after the release.
