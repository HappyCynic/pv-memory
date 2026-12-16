# End-to-end results (task 6.1)

Run 2026-12-16 by the maintainer against their own deployment of v0.2.0 (encrypted mode), reached through an MCP
gateway, from the work Claude client, rather than a test deployment with synthetic data. The note's contents and the
deployment's details are left out of this record.

## What happened

| Step | Result |
| --- | --- |
| `inbox_draft` given to every client | Approved as one configuration proposal (`affects_proposer` flagged); live without a restart |
| `memory_draft_note` from the work client | Note filed in the core vault's `_inbox/` with `drafted_by` |
| Lines recorded with `memory_remember` (`user_inbox`) | Held for the note's verdict |
| A line deleted in the notes app before approving | The note's revision changed; the review was shown again before the verdict |
| Note approved | The fact from the deleted line was rejected; the others were returned by recall |
| Archive | After the next flush and the notes app's sync, the note was in `_inbox/_settled/2026/` |

## Findings

- **Gateway tool lists.** The gateway kept two entries for the same server. After the upgrade, one entry showed the
  new tool and the other did not until the maintainer adjusted that entry's settings; the server itself answered
  the refresh with all 16 tools. Deployments behind a gateway should refresh every entry for the server after an
  upgrade and check per-entry tool selections.
- **Timing.** The archive move appears after the flusher's interval (`committer.interval_minutes`, 5 minutes by
  default) plus the notes app's own sync, not at once.
