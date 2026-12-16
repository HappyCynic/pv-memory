# Design: add-client-integrations

## Context

- **The inbox.**
  - `_inbox/` exists in the template with a README, and the records schema already has `source_kind: user_inbox`. Rules already count `user_inbox` as a first-party user source (`USER_SOURCES` in `core/rules.py`).
  - Read-only clients' generated instructions already end replies with a "Memory candidates" block for the user to paste into the inbox.
  - Nothing reads the inbox yet. The obsidian codec decodes only typed records, and an inbox note has no type.
- **The plugin.** `plugin/pv-memory-claude-code/` holds a manifest, `hooks/hooks.json`, two scripts (`session_start.py` and `stop_nudge.py`) and a copy of the skill. It has no tests, `claude-code` is hard-coded, and there is no marketplace file.
- **The dashboards.** The four `.base` files live in `storage/backends/obsidian/dashboards/`, and the obsidian spec already makes them optional. Nothing writes them into a vault.
- **The write path.** The flusher is the only store writer. A `Changeset` carries creates, edits, appends and config writes. Commits are refused without `Refs`, and an edit may only touch `MACHINE_OWNED` fields.
- **Claude connectors.** Claude custom connectors accept a fixed credential in a request header, including `Authorization: Bearer <token>`, on every plan. So Claude reaches pv-memory directly, with no OAuth (ADR-020).

## Goals / Non-Goals

**Goals:**
- Inbox notes become first-party claims through an agent and the user's verdict, with no model on the server.
- The Claude Code plugin is tested, configurable and installable.
- The dashboards install when a deployment opts in.
- Inbox triage by any client its scope permits, with no client named in code.
- A guide for connecting Claude, the client used for this slice's live test.

**Non-Goals:**
- Files in the inbox (Files track), and extraction by the server (ADR-003).
- Guides or live tests for ChatGPT, Gemini (needs an OAuth gateway) and Muse.
- Updating dashboards that are already installed.
- Mirror edits feeding the inbox (ADR-012).

## Decisions

### Inbox notes are a canonical collection, read by the backend
- **How the codec reads them.** The obsidian codec decodes each `*.md` file under `_inbox/` except `README.md` as `type: inbox_note`.
  - **id:** `inb-` plus a short hash of the path relative to the store, so it stays stable while the note keeps its path.
  - **Text:** the note's body is the text, and frontmatter, if any, gives `sensitivity` and `ingested`.
  - Other files are not notes.
- **Schema.** `records.schema.json` gains an `inbox_note` definition (`id`, `type`, `ingested`, `sensitivity`, `body`).
- **What pv-memory may set.** `MACHINE_OWNED["inbox_note"] = {"ingested"}`. The codec's `edit_fields` adds frontmatter to a note that has none, leaving the body byte for byte as it was. A note's revision is the backend's revision of the file, so a user edit changes it.
- **Why the backend, not core.** Core never parses native formats (invariant), and another backend may hold its inbox somewhere else entirely.

### Review queue kind `inbox`
- **Where it sits.** `REVIEW_ORDER` places `inbox` after `config_change`.
- **What each item holds.** Items come from the index rows of type `inbox_note` that aren't ingested and are within the reader's labels; unlabelled notes take the deployment's default label. Each item has the note id, the text as its statement, the revision and the verdicts `approve`, `reject` and `skip`.
- **Counting.** `pending_review` counts these notes like any other kind.
- **Verdicts.**
  - `approve` and `reject` queue an `ingested: true` edit against the revision the user saw, which the flusher applies.
  - A stale revision is refused, the same as for other kinds.
  - `skip` does nothing.
  - "Approve" means the user agreed the note was recorded as shown; "reject" means nothing in it is worth keeping. Neither runs a model.
- **Contract.** `memory_review.kinds` gains `inbox`, an additive enum value.
- **Alternative rejected:** auto-marking a note ingested when the first claim quoting it is written. A candidates block holds several facts, and marking it on the first would drop the rest. It would also take the user out of the loop.

### `inbox_quote_found` guards `user_inbox` claims
- **The check.** A new check in the closed vocabulary joins the write gate. For `source_kind: user_inbox`, it passes only when `user_quote`, with surrounding whitespace trimmed, is a substring of a pending inbox note's body that the writer can read. Otherwise it blocks, with a refusal that tells the agent to quote the note's own words.
- **Not overridable.** Unlike `has_user_quote`, it can't be overridden. An inference has its own path (`client_inferred` with `override_reason`).
- **Why.** `user_inbox` carries first-party trust, so without this guard an agent could launder its own inferences as the user's notes.
- **Routing.** Claims are otherwise routed by the writer's scope: direct, quarantine and so on. A read-only client can't ingest at all.

### Who may triage
- **Scope, not name.** Inbox triage uses the permissions every other write and review already uses (ADR-001). Read labels decide which notes a client sees. Write mode decides whether it can record their facts, and where they go: direct, quarantine, or refused for `none`. `verdicts` decides whether it can settle a note.
- **No new permission.** A separate "may triage" setting was considered and rejected: triage is exactly writing plus verdicts, and a second switch could disagree with them.
- **Testing.** Tests run triage under a client other than `claude`, so no name is assumed.

### Plugin
- **Client name.** `session_start.py` reads `PV_MEMORY_CLIENT`, defaulting to `claude-code`, so a user with a second Claude Code client (a work one, say) sets it in that environment.
- **Stop hook.** `stop_nudge.py` keeps its behaviour. Its tests feed synthetic transcripts in the JSONL shape Claude Code writes, and check the durable-text, already-written, `stop_hook_active` and unreadable-input paths.
- **Marketplace.** A repository-level `.claude-plugin/marketplace.json` lists the plugin by its manifest name with `source: ./plugin/pv-memory-claude-code`. The README gives the install steps (`/plugin marketplace add <repo>`, then `/plugin install pv-memory@<marketplace>`), checked against the current Claude Code plugin docs during apply.
- **Skill copy.** It stays a copy, since plugins can't reference files outside their folder, and a test keeps it identical to `skills/`.
- **Nothing deployment-specific.** The plugin carries no MCP server entry; the user adds the server with `claude mcp add`.

### Dashboards installed through the port
- **The port.** It gains `missing_views() -> list[str]`, which is empty by default, and `Changeset.views: bool`.
- **The obsidian backend.**
  - It reports missing dashboards only when `PV_MEMORY_OBSIDIAN_DASHBOARDS=install`.
  - On `apply` with `views=True`, it writes only the files still missing at write time. A file present by then is skipped, never replaced.
- **The flusher.**
  - Each cycle, it checks `missing_views()` on the core store and, if any are missing, applies a changeset of its own.
  - Trailers: `Refs: dashboards`, `Client: pv-memory`, `Scope: system` and `On-Behalf-Of` from settings.
  - That keeps the single-writer and attribution invariants without core knowing the `.base` format.
- **Never overwrite.** Users edit Bases views in Obsidian, and an overwrite would silently discard their edits (no silent merges). To get a new shipped version, the user deletes the file.

### Client guide
- `docs/clients.md` gets a Claude section:
  1. Add a custom connector with the deployment's `/mcp` URL, reached through the user's own gateway or proxy (the example compose file binds to loopback).
  2. Choose "Authorization: Bearer" and paste the token.
  3. Use a client name the token allows; the template's is `claude`.
  4. Run the `onboarding` prompt if the configuration is still the template's.
  5. Paste the client's generated instructions from `memory://instructions/<client>`.
- The guide is checked for placeholder-only hosts and tokens.
- The design doc's client table points to it.

## Risks / Trade-offs

- **Ingestion needs an agent.** A deployment with no write-capable, verdict-capable client never ingests its inbox. That's acceptable, since onboarding needs such a client anyway. The weekly report (Phase 3) can count pending notes.
- **Ids follow paths.** Renaming or moving a note changes its id, so it shows up again as a new pending note. That's accepted: renames are rare, and an already-ingested note keeps its `ingested` flag when moved.
- **Substring matching.** A short quote such as "tea" could match an unrelated note. That's still first-party text the user wrote, and the verdict step keeps the user in the loop.
- **Connector setup screens.** The Claude setup steps can change. The guide links to Claude's own connector docs rather than copying screen-by-screen steps.
