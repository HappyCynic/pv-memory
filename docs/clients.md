# Connecting clients

Every client reaches pv-memory the same way, and what it may do is set by its scope in the deployment's configuration, never by which client it is (ADR-001). This guide covers what each client needs to connect to your own deployment. Hosts and tokens below are placeholders: use your own, and keep them out of any repository.

## What every client needs

- **The server's address.** It's the deployment's `/mcp` endpoint, reached through your own gateway or proxy, for example `https://memory.example.com/mcp`. The example compose file binds the server to loopback (`http://127.0.0.1:8080/mcp`), so anything off the host goes through the proxy you put in front.
- **A bearer token.** Every call carries one (ADR-020). Its entry in the server's `config/pv-memory.yaml` lists the client names it may claim. Create it with `uv run pv-memory hash-token` (see [quick-start.md](quick-start.md), step 5).
- **A client name.** The agent passes it to `memory_context` as `client`. It must be a client in the deployment's scopes config, and the token must allow it. The template's names are `claude`, `claude-code`, `chatgpt`, `gemini` and `muse`. Onboarding can add, rename or remove clients. Until a client's instructions are installed, its first call may use the wrong name and be refused under `token_allows_client`. When the token allows one name, the refusal tells the agent to use it; when it allows several, the agent asks you which one.
- **Account-level instructions.** pv-memory generates them for each client from that client's scope, labels and pins. Read them from `memory://instructions/<client>`, or with `uv run pv-memory instructions <core store> --client <name>`, and paste them where the client keeps standing instructions. Paste them again whenever a change affects that client: the revision changes.

What a client may do (write directly, write to quarantine or only read; record your verdicts; which labels it reads; triage the inbox) comes from its scope. Change it in the onboarding conversation, not here.

## Claude

Claude connects through a custom connector. Claude's own guide to adding one is at [Add a connector that isn't in the directory](https://claude.com/docs/connectors/custom/remote-mcp); the steps here are what pv-memory needs from it.

1. In Claude's connector settings, add a custom connector with the server's address, for example `https://memory.example.com/mcp`.
2. For authentication, choose a fixed credential sent as `Authorization: Bearer` and paste the token. Claude adds the `Bearer` scheme for you when you pick that option, so paste only the token. See [Authentication for connectors](https://claude.com/docs/connectors/building/authentication).
3. Use a client name the token allows. The template's is `claude`. If you use more than one Claude account, give each its own name (for example `claude-work`) in onboarding, and a token that allows it.
4. Start a chat and ask Claude to call `memory_context`. While the configuration is still the template's, it reports `onboarding: "pending"`; start the `onboarding` prompt, or ask Claude to follow the onboarding guide from `memory_config`.
5. Paste the client's generated instructions from `memory://instructions/claude` (or your client's name) into Claude's profile or project instructions.

A connector added on the web is also available in Claude's other apps. To check the connection, ask Claude what it remembers about you: it should call `memory_context` and then `memory_recall`.

## Claude Code

Add the server with its token, then install the plugin, which reminds Claude to load memory at the start of each session and nudges a write when you say something worth keeping. See [the plugin's README](../plugin/pv-memory-claude-code/README.md).

```bash
claude mcp add --transport http pv-memory https://memory.example.com/mcp --header "Authorization: Bearer <token>"
```

## Other clients

Any MCP client that can send a fixed `Authorization` header can connect the same way, with its own client name and a token that allows it. Guides for ChatGPT, Gemini and Muse will follow. Gemini's custom apps require OAuth, which pv-memory does not do (ADR-020), so Gemini needs an OAuth-capable gateway in front that sends one of your tokens.

## The inbox

Notes you write in the core vault's `_inbox/` folder, including "Memory candidates" blocks you paste from a read-only client, wait in the review queue. Any client whose scope lets it write and record your verdicts can go through them with you: say "let's review memory". Once you approve or reject a note, pv-memory moves it to `_inbox/_settled/<year>/`, where it stays as the evidence its facts point to.

### Drafting from documents and transcripts

A client whose scope's `may_write` includes `inbox_draft` can turn a document, meeting transcript or tool output into a note for you to check (`memory_draft_note`). The note is marked `drafted_by` that client, and nothing in it is your fact yet:

1. The client drafts the note and records each line from it with `memory_remember` (`source_kind: user_inbox`). Those facts are held.
2. You read the note, in your notes app or through the client, and edit or delete lines. The client records changed lines again.
3. You approve the note: the facts whose lines are still there become current, marked as approved by you but drafted by the client (`attribution: derived`, `trust: first-party`). The facts whose lines you removed are rejected. Rejecting the note withdraws all of them.

A note drafted from a meeting or message can cite it in `references` (its domain, the master's own id, and a label). The facts recorded from the note cite it too, so you can find the meeting a fact came from. Only the pointer and label are kept; the master stays the source of truth.

To get the same treatment for a draft another tool made, paste it into a note with `drafted_by: <tool name>` in its front matter (see the inbox README in your vault). Give a client `inbox_draft` in the onboarding conversation.
