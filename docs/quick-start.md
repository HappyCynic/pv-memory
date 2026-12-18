# Quick start

This gets a pv-memory server running and a first client connected. It covers only what must be right before any client can connect: the image, the compose files, the settings, the stores, the tokens and the first connection. Everything after that, which clients you use, what they may read and write, your sensitivity labels, which servers own which domains, is configured in the onboarding conversation (step 7), not by editing files.

Backend details, sync services, Git remotes, encryption and security checks are in [setup-obsidian.md](setup-obsidian.md).

## 1. Get the image

Build it from this repo (the compose files do this with `--build`), optionally with extras:

```bash
cd deploy
PV_MEMORY_EXTRAS=fastembed docker compose -f docker-compose.yml build
```

`fastembed` adds local vector search and the default canonicalizer model (ADR-019); `fuzzy` adds the fuzzy canonicalizer. Leave `PV_MEMORY_EXTRAS` empty for the smallest image.

CI also publishes an image without extras to `ghcr.io/happycynic/pv-memory`, tagged by version (from `v0.1.0` on), commit and branch, for linux/amd64 and linux/arm64. To use it, replace the `build:` block in `x-image` with `image: ghcr.io/happycynic/pv-memory@sha256:<digest>` in your deployment's own compose file; each release's notes give the digest. A second image, tagged `x.y.z-fastembed` (and `latest-fastembed`), adds the fastembed extra: the server then matches names with the cross-encoder canonicalizer (ADR-019) and can use the fastembed embedder. Use it for the server service and keep the scheduler on the image without extras; downloaded models are kept in `models/` under `PV_MEMORY_DATA_DIR`.

## 2. Choose a sync mode and its compose files

| Sync mode | Compose files | Secrets in `deploy/secrets/` |
| --- | --- | --- |
| Files (an outside service syncs the vault folders) | `docker-compose.yml` | None |
| Git (the scheduler pulls and pushes) | `docker-compose.yml`, `docker-compose.git.yml` | Deploy keys, `known_hosts` |
| Encrypted (Git, Fit-encrypted remote) | as Git, plus `docker-compose.encrypted.yml` | As Git, plus `encryption_password` |

## 3. Settings

Copy `.env.example` to `.env` at the repo root (it is git-ignored) and set what you need. Every setting the server, the scheduler and the image read:

| Setting | What it does | Default |
| --- | --- | --- |
| `PV_MEMORY_DATA_DIR` | The data volume: index, journal, write-ahead log | `/data` in the image |
| `PV_MEMORY_INDEX` | Another path for the search index | `index.sqlite` in the data directory |
| `PV_MEMORY_CORE_STORE` | The core vault | `/data/stores/mem-core` |
| `PV_MEMORY_EPISODES_STORE` | The episodes vault | unset |
| `PV_MEMORY_SYSTEM_STORE` | mem-system, the local Git repo for the ledger | `/data/stores/mem-system` |
| `PV_MEMORY_SYSTEM_REPO` | A backup remote for mem-system | unset |
| `PV_MEMORY_BACKEND` | Storage backend | `obsidian` |
| `PV_MEMORY_OBSIDIAN_SYNC` | `files`, `git` or `encrypted` | `files` |
| `PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE` | Encrypted mode: the password file | unset |
| `PV_MEMORY_OBSIDIAN_DASHBOARDS` | `install` has the flusher add the four Obsidian Bases dashboards missing from `_system/dashboards/`; it never replaces one already there | unset (none installed) |
| `PV_MEMORY_CONFIG` | The server config file with the bearer tokens | `config/pv-memory.yaml` (`/app/config/pv-memory.yaml` in the image) |
| `PV_MEMORY_HOST`, `PV_MEMORY_PORT` | Where the server listens inside the container | `0.0.0.0`, `8080` |
| `PV_MEMORY_BIND` | The host address the example compose file publishes the port on | `127.0.0.1` (loopback only) |
| `PV_MEMORY_EMBEDDER`, `PV_MEMORY_EMBED_MODEL`, `PV_MEMORY_EMBED_CACHE` | Vector search (needs the `fastembed` extra) | `none` |
| `PV_MEMORY_CANONICALIZER`, `PV_MEMORY_CANONICALIZER_MODEL`, `PV_MEMORY_CANONICALIZER_THRESHOLD` | The canonicalizer (ADR-019) | the cross-encoder with `fastembed`, else none |
| `PV_MEMORY_ON_BEHALF_OF` | The name in every changeset's On-Behalf-Of trailer | `the user` |
| `PV_MEMORY_EXTRAS` | Extras built into the image | none |
| `PV_MEMORY_SCHEMAS` | Where the schemas are | `/app/schemas` in the image |

## 4. Create the stores

Seed the vaults from `vault-templates/` on the data volume, as [setup-obsidian.md](setup-obsidian.md) section 2 shows, and connect them to your sync service or Git remotes (sections 3a–3c). Leave the template's `_system/` configs as they are: onboarding changes them for you.

## 5. Tokens

Every request except `GET /healthz` needs a bearer token (ADR-020). Copy `config/pv-memory.example.yaml` to `config/pv-memory.yaml`, run `uv run pv-memory hash-token` once per token, and list in each token's `clients` the client names it may claim: one token per gateway or client, or one shared token listing several. Keep the tokens in your gateway's or client's secret store; the file holds only their hashes.

## 6. Start the server and connect a first client

```bash
cd deploy
docker compose -f docker-compose.yml up -d --build
```

The server binds to loopback only. To reach it from elsewhere, put your own gateway or proxy in front; it still needs to send one of the tokens. Connect a first client with its token, for example Claude Code:

```bash
claude mcp add --transport http pv-memory http://127.0.0.1:8080/mcp --header "Authorization: Bearer <token>"
```

Use a client whose scope may record your approvals (`claude` or `claude-code` in the template), and a token that lists it.

## 7. Configure memory by conversation

In that client, start the `onboarding` prompt (or ask the agent to call `memory_context`; while the configuration is still the template's, it reports `onboarding: "pending"`). The agent asks one topic at a time how you want to use memory, turns each answer into a proposal, and asks you to approve it in `memory_review`. Nothing changes until you approve it. The last topic installs each client's account-level instructions: the agent gives you the text from `memory://instructions/<client>` to paste into that client's account, project or custom instructions, and does so again whenever a later change affects that client. From now on, configuration continues there. To connect your other clients, see [clients.md](clients.md).
