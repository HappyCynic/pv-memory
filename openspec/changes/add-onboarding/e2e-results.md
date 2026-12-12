# End-to-end results (task 6.1)

Run 2026-12-11 against a local Docker deployment (Docker Desktop on macOS) in files mode, with synthetic vaults copied
from `vault-templates/`, no `.env`, a server config file with one token allowing `claude-code`, and one synthetic claim
labelled `work` ("Jane leads the Atlas project at Acme Corp"). The data volume was read only from inside the
containers. A separate Claude Code session, connected with the token, acted as `claude-code`.

## What happened

| Step | Result |
| --- | --- |
| `memory_context` | No `onboarding` field (see "Test setup" below) |
| `memory_recall` "Which project does Jane lead?" | Abstained: `claude-code` could not read `work` |
| The `onboarding` prompt | Not fetched by the session (this Claude Code session exposes no MCP prompts). Fetched over HTTP instead: `prompts/list` lists `onboarding` with a `handle` argument, and `prompts/get` returns the generated text with the revision, topics, clients, labels and domains |
| `memory_configure` ×2 | Two proposals filed, each with the user's words: add label `kids` ("About the children"), and add `work` to `claude-code`'s read labels. A first attempt sending the label's value as an object was refused with `config_invalid`, and refiled correctly |
| `memory_review` | Both listed as `config_change` with revisions; the second flagged as widening its own client's access |
| The user approved both | The first applied. The second was refused with `stale_revision` and applied after the user approved it again (see "Found and fixed") |
| `memory_config` | `kids` among the labels; `claude-code` reads `work` |
| `memory_recall` again | Returned "Jane leads the Atlas project at Acme Corp", with no restart |
| The vault | `_system/scopes.md` rewritten in place: only the changed lines differ, comments and prose kept, and the onboarding marker removed |
| The ledger | One changeset with both config changes, each naming the proposal, `proposed_by`, `approved_by` and the user's quote |

## Found and fixed

- **Approving one proposal made the other stale.** A proposal's revision included the whole configuration's revision,
  so any approval changed every other pending proposal's revision, even one touching other keys. Onboarding files
  many proposals, so the user would have had to re-approve after every approval. The revision now covers the
  operations and what their targets hold now; approval still re-validates the whole configuration
  (`test_configuration__approval_applies_the_change__other_proposals_stay_current`).
- **A comment orphaned by the marker's removal.** The template explained `onboarding_template_rev` in a comment above
  it, which stayed behind when the first approval removed the marker. The explanation moved into the note's prose.

## Test setup, not a defect

Onboarding was not reported as pending because the test vault's `policies.md` had been edited to a one-minute flush
interval before the run: to pv-memory that is a hand edit, which correctly ends the pending state. The pending state
is covered by `test_onboarding__onboarding_status__fresh_deployment_flagged`.

## Follow-up fixes before a live onboarding test (2026-12-11)

- **The prompt takes the client's name, not a handle.** In Claude Code an MCP prompt is a slash command
  (`/mcp__<server>__onboarding`); asking for a handle meant calling `memory_context` first and pasting its result. The
  prompt now takes `client`, and the call's bearer token must allow it, as for every tool.
- **Clients are told what `onboarding: "pending"` means.** The generated instructions of a client that may configure
  say to offer the onboarding prompt when `memory_context` reports it pending
  (`test_instructions__generated_from_config__onboarding_offered_by_clients_that_may_configure`).

## Found in the live onboarding test (2026-12-11)

The user ran onboarding live against a fresh deployment of the template.

- **Single facts could not be relabelled.** The agent planned to move specific facts (the user's job to `work`, family
  to `family`), but `relabel` moved every claim with a label. `relabel` now takes an optional `records` list, as
  design decision 4 always described (`test_configuration__label_removal_blocked_while_in_use__relabel_listed_claims`).
- **The agent read "onboarding" as "tell me about yourself".** Seeing `onboarding: "pending"` without instructions, it
  started storing facts and never loaded the prompt, so it also could not tell that tokens separate clients.
  `memory_context` now carries `onboarding_hint` with the pending status: what it means, to offer the `onboarding`
  prompt with the client's name, that it sets up clients, labels and access rather than remembering facts, and that
  each client needs a token listing it.
- **Agents cannot always fetch MCP prompts.** In Claude Code only the user can start a prompt (as a slash command);
  asked to "start the onboarding flow" after the first approved change had ended the pending state, the agent found
  no way to the questions and fell back to collecting facts. `memory_config` now also returns `onboarding_guide`, the
  same generated text as the prompt, so any client that may configure can run onboarding at any time, and
  `onboarding_hint` points to it (`test_onboarding__onboarding_prompt__guide_in_memory_config`).
- **Observed, not changed:** the approved proposal carried the user's quote "go", the user's word, but a thin record of
  what was asked for. The quote check only requires the user's words; the statement in the review item and ledger
  says what changed.
- **A removed client left an empty entry, and every later proposal failed.** The first approved proposal renamed
  `claude` to `claude-personal` (set the new client, remove the old). The flusher's leaf-by-leaf merge removed each of
  `claude`'s settings but left `claude: {}`, which the scopes schema rejects, and it then put the config it read back
  into the index without validating it. Every later proposal was checked against that broken configuration and
  refused with `scopes/clients/claude: 'write_mode' is a required property`. Fixed: a removal prunes the mappings it
  empties; the flusher validates a merged config before writing it (holding the operation as a conflict naming the
  path if it would be invalid) and never indexes a config that fails validation; new lists are written inline, in
  the template's style (`test_configuration__config_conflict__removed_client_leaves_no_empty_entry`,
  `test_configuration__config_conflict__invalid_merge_held`).
- **A work-only client's unlabelled facts defaulted to `personal`,** which that client cannot read. Fixed at the user's
  request: a client's scope may set `default_label`, which its unlabelled writes take; it must be one of the client's
  read labels (`test_records__client_default_label__*`). The onboarding prompt shows it and asks about it under
  "who may read what".
- **Onboarding never told the user to install each client's account-level instructions,** although they are generated
  from that client's scope, labels and pins and change whenever onboarding changes them. The session also reported
  "no resources", because clients do not list resource templates such as `memory://instructions/{client}`. Fixed at the
  user's request: the last topic installs each client's instructions, and the guide lists each client's
  `memory://instructions/<client>` with its current revision and says to reinstall when a change affects that client.
  The resource now renders from the live configuration, so an approved change shows before the flush
  (`test_onboarding__onboarding_prompt__account_instructions_listed`).

## Second live run (2026-12-11, from template state)

Onboarding ran start to finish as `claude-code`: three clients kept, ChatGPT read-only, the Claude app quarantined,
approvals off for both, built-in memory set per client, `work` replaced by `pearson` with a relabel, read labels,
domain owners, and a 3,000-token answer budget, each as an approved proposal. Findings:

- **A change to a key nothing reads was accepted.** The agent set `authorities/email/...` instead of
  `authorities/domains/email/...`; the config schema leaves its top-level objects open, so the proposal passed and the
  approved values sat unread. The user had to approve a second proposal to remove them. Fixed: an operation whose key
  the schema does not define is refused under `config_invalid`, naming the key and the settings defined there
  (`test_configuration__propose_a_change__unknown_key_refused`). Free-form maps (clients, labels, domains) still take
  any name. The schema itself is unchanged, so existing configs still load.
- **The instructions resource failed** with SQLite's "objects created in a thread can only be used in that same
  thread": the SDK runs a synchronous resource in a worker thread, but the index connection belongs to the loop's
  thread, where the async tools opened it. The agent fell back to the CLI, which reads the store and so showed
  instructions from before the committer's next batch. Fixed: the resource is async like the tools
  (`test_instructions__revision_and_surfaces__resource_served_after_tools`, which fails against the old handler).
- Not a bug: approvals say changes reach the store "within about 5 minutes". The flusher runs every 15 seconds but
  commits in batches on `committer.interval_minutes`; the server reads the approved change at once.
