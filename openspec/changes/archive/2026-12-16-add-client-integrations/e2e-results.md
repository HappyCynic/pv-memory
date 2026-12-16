# End-to-end results (task 4.2)

Run 2026-12-16 by the maintainer against their own deployment of v0.1.2 (encrypted mode), reached through an MCP
gateway, rather than a test deployment with synthetic data. The note contents and the deployment's details are left
out of this record. The client was Claude Code connected through the gateway; Claude (claude.ai) was already connected
to the same deployment the same way.

## What happened

| Step | Result |
| --- | --- |
| A note written in the notes app's `_inbox/` | Listed by `memory_review` (kind `inbox`) once the notes app's sync had pushed and the watcher's next pass ran (about two minutes); not listed before the push |
| First note, rejected by the user | No claim recorded; verdict `reject` at the shown revision accepted, note settled |
| Second note | One `user_inbox` claim quoting the note, with a label the user chose, routed `semantic`, first-party |
| Verdict `approve` at the shown revision | Accepted; the note left the queue |
| `memory_recall` | Returned the new claim at once (`pending_commit`) |
| Plugin installed from the repository's marketplace | Installed; the SessionStart hook ran in a new session |

## Findings

- **Client name.** The SessionStart hook tells Claude to call `memory_context` as `claude-code` unless
  `PV_MEMORY_CLIENT` is set. The deployment names its Claude Code clients per account, so the first call was refused
  by `token_allows_client`; it worked after the session used the right name. The plugin README documents the
  variable, but the install steps do not mention it. Tracked with the refusal wording in #41; the README's install
  steps should say to set it.
- **Reject keeps claims.** Rejecting a note does not retract claims already recorded from it. Not hit here (no claim
  was recorded from the rejected note); tracked in #42 (`add-drafted-inbox-notes`).
