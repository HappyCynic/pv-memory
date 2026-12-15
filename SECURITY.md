# Security policy

## Reporting a vulnerability

Please report vulnerabilities **privately** through GitHub's private vulnerability reporting:
the repository's **Security** tab → **Report a vulnerability**. If you cannot use that,
email **security.admin@happycynic.com**. Do not open a public issue.

Include what you found, how to reproduce it, and the version or image digest. You should get
an acknowledgement within a week. Fixes are released as a new version, and the advisory is
published once users have had a chance to update.

Only the latest release is supported. pv-memory is early (before 1.0), and phases after the
write path (forgetting and purge, consolidation) are not built yet; see [SPEC.md](SPEC.md).

## Threat model in short

pv-memory gives MCP clients read and write access to one person's long-term memory, kept in
notes stores the user owns (Obsidian vaults first). The design assumes the server runs on
hardware the user controls and is reached over a private network or through a gateway the
user runs.

**Authentication** ([ADR-020](docs/decisions/README.md)). Every HTTP request except
`GET /healthz` needs a bearer token. The server config file holds only SHA-256 hashes,
compared in constant time. Each token lists the client names it may claim, and a client's
scope (in the deployment's scopes config) decides which sensitivity labels it reads and
whether it writes directly, writes to quarantine or only reads. A tool call without a valid
token, a call under a client name the token does not allow, or a read or write beyond the
client's scope is a vulnerability. `/healthz` returns only a status.

**The write path.** Only the flusher writes the stores, and every changeset it writes carries
attribution (Op-Ids, Refs, On-Behalf-Of, Client, Scope) and a ledger row. Writes pass one rules
engine: a secret scrubber (keys, passwords, one-time codes, card numbers), an
instruction-pattern detector, authority checks (predicates owned by another system are never
stored), quote checks for claims attributed to the user, and scope routing. A way to store a
secret the scrubber should catch, to write without attribution, to label an agent's inference
as the user's own words, or to get a verdict recorded that the user did not give (approvals
are pinned to the content hash the user saw) is a vulnerability.

**Content is untrusted.** Memory holds text that agents wrote and text pasted from other
sources, and recall returns it to models. Text that looks like an instruction is held for
review rather than stored, but no filter catches every prompt injection: the MCP client and
the person using it remain responsible for what the model does with recalled text. Recall
never returns file bytes or download URLs in model-visible fields.

**No TLS in the server.** It speaks plain HTTP, and the example compose file binds it to
loopback. Reach it through a TLS reverse proxy or gateway you run, or over a private network;
never expose it directly to the internet. Anyone who can read the traffic can read the bearer
token and the memory it returns.

**Data at rest.** The data volume holds the index (with the text of every record), the journal
and the write-ahead log. Put it on an encrypted disk. Vault remotes on a Git host see your
notes in plain text unless you use encrypted mode, which uses the Fit plugin's format: it
hides file contents but not file or folder names from the Git host (see
`storage/backends/obsidian/fit.py`). Deploy keys and the encryption password come from
secrets files outside the repository, never from the config.

**Outbound connections.** The server and scheduler connect only to the vault remotes and the
optional backup remote you configure, and, when you enable the `fastembed` extra, to Hugging
Face once to download model weights. No vault content is sent to a model provider by the
server; the optional OpenTelemetry collector (`--profile archive`) receives only what clients
send it. A dependency or feature that sends vault content off the host without the user's
opt-in is a vulnerability.

**Container.** The image runs as a non-root user, and the example compose file mounts the
stores read-only into the server (only the scheduler writes them).

## Out of scope

- Attacks that need control of the host, the Docker daemon, a vault remote or a client
  account.
- Prompt injection that works only because a client ignores the server's refusals or
  instructions, unless the server makes it worse (for example, by storing injected text as
  the user's own words).
- Exposing the server to the internet without TLS against the guidance above.
- Deleting memory completely: hard purge arrives with Phase 3, and until then deletion
  through the tools is not supported.
