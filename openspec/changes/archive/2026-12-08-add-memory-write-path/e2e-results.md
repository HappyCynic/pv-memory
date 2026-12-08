# End-to-end results (task 10.1)

Run 2026-12-08 against a local Docker deployment (Docker Desktop on macOS, Compose 5.5) in files mode, with
synthetic vaults copied from `vault-templates/`, the committer interval set to 1 minute, and no `.env`. The client
was a separate Claude Code session connected over Streamable HTTP as `claude-code`, with no credential (ADR-006).

## Part 1: writes, flush and approval (passed)

| Step | Result |
| --- | --- |
| `memory_remember` "Jane works at Initech" | Receipt `pending_commit`; recall returned it and `memory_get` showed `status: pending_commit` before any flush |
| `memory_supersede` to Acme Corp | Recall returned only Acme Corp at once |
| `memory_log_episode` | Receipt `pending_commit` |
| Pin request, then `memory_review` and `memory_verdict` approve with the shown rev | Request listed with its rev; verdict accepted |
| Flush (one pass, 21:48:03) | 6 operations to mem-core and 1 to mem-episodes; all 7 `committed` in the log |
| Vault after the flush | The Initech claim has `superseded_by` and `valid_to`, its value unchanged; the Acme Corp claim is current; the pinned record has `approved_by: user` and `approved_rev`, and the request `review: approve` with `pin`; the episode is a section of `2026/12/2026-12-08--claude-code.md` |
| Ledger in mem-system | One commit per store with Op-Ids, Superseded, Refs, On-Behalf-Of, Client and Scope; `ledger/2026-12.jsonl` has one line per changeset; the access journal committed separately |
| Activity record | `_system/activity/2026-12-08.md` lists each core operation once, with client and record id |
| `memory_context` after the flush | The pin under `pinned` without `approval: lapsed`; the Acme Corp claim no longer `pending_commit` |

## Part 2: conflict (passed)

The Acme Corp claim's `valid_to` was edited in the vault (to 2026-11-30, indexed by the watcher, then to 2026-11-29,
not yet indexed). The client then superseded the claim with Globex.

- The flush committed the new Globex claim and held the supersede operation (`superseded_by` and `valid_to`): the
  log shows it `held`, "conflict: waiting for the user's verdict".
- `memory_review` listed the conflict first: field `valid_to`, base `2026-11-30`, user `2026-11-29`, ours
  `2026-12-08`, with verdicts `approve`, `reject`, `change`, `skip` (all in the tools v1 list).
- The vault kept the user's value; the held operation was not applied on later flushes.

## Found and fixed during the run

- **`pending_review` undercounted.** `memory_context` counted only quarantine items, so a pending skill proposal
  showed as 0. It now counts everything `memory_review` lists (`test_recall__context_bootstrap__pending_review_counts_every_kind`).

## Test-harness fault, not a product defect

The first attempt applied every operation twice. The cause was reading `wal.sqlite` with the `sqlite3` CLI on the
macOS host while both containers had it open: Docker Desktop's file sharing does not carry SQLite's locks or its
shared-memory index between the host and the containers, so the host reader checkpointed and reset the log under
them, dropping the flusher's `committed` marks. Reads from inside the containers, with long-lived connections in both
containers, stayed consistent (checked directly). The deployment docs now say not to open the data volume's SQLite
files from the host while the containers run. The run above was repeated from a fresh deployment.

## Follow-ups (not in this change)

- `vault-check` could warn when a claim's `valid_to` is before its `valid_from` (the test edit above made one).
- Frontmatter written by pv-memory is in alphabetical field order (records pass through sorted JSON in the log and
  index); harmless, but it reads less naturally in Obsidian than the template order.
- In files mode the watcher re-indexes the flusher's own writes as user edits (`authored_by`).
