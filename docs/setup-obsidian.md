# Setting up the Obsidian backend

Start with the [quick start](quick-start.md); this guide adds the backend's detail. It sets up the three vaults the obsidian backend uses on the server, in any of its three sync modes, and measures the Phase 0 gate. How the vaults reach your own devices is your choice of sync service or Git client; this guide covers only the server side. Design sections: Obsidian backend (vault topology, sync modes); Storage backends (logical stores and tiering). Decision: ADR-005.

## 1. Choose a sync mode

| | Files mode (default) | Git mode | Encrypted mode |
| --- | --- | --- | --- |
| What pv-memory does | Reads (and from Phase 2, writes) the vault folders on its data volume | The same, and also pulls from and pushes to a Git remote | As git mode, decrypting what it pulls and (from Phase 2) encrypting what it pushes |
| What keeps devices in sync | An outside service you run, such as a sidecar running [Obsidian Headless](https://obsidian.md/help/headless) or the Obsidian desktop app with community sync plugins | Any Git client on each device, pointed at the same remote | The [Fit](https://github.com/joshuakto/fit) plugin on each device, with the same encryption password |
| What the Git host sees | No Git host | Your notes | Encrypted contents; file and folder names are only weakly hidden (see 3c) |
| Backend history | None; pv-memory's ledger covers its own changes | Git | Git |
| Purge | Best effort: the sync service may keep old versions or a trash | Rewrites Git history | Rewrites Git history |

Set the mode in `.env`:

```bash
PV_MEMORY_BACKEND=obsidian
PV_MEMORY_OBSIDIAN_SYNC=files   # or git, or encrypted
```

If your sync service or Git remote is hosted off the server, memory leaves the host. That counts as cloud residency under the design's residency rules (ADR-011).

Each mode puts your memory in different hands. Read section 7, Security considerations, before you choose.

## 2. Create the vaults

Seed three folders from this repo's templates on the server's data volume:

| Vault | Seed from | Who reads it |
| --- | --- | --- |
| mem-core | `vault-templates/mem-core` | pv-memory and every device |
| mem-episodes | `vault-templates/mem-episodes` | pv-memory and desktop devices only |
| mem-system | `vault-templates/mem-system` | pv-memory only |

```bash
cp -R vault-templates/mem-core /data/stores/mem-core
cp -R vault-templates/mem-episodes /data/stores/mem-episodes
cp -R vault-templates/mem-system /data/stores/mem-system
git -C /data/stores/mem-system init -b main && git -C /data/stores/mem-system add . \
  && git -C /data/stores/mem-system commit -m "Seed from pv-memory templates"
```

mem-system is a local Git repo in every mode, because pv-memory's ledger is its commit history. It needs no sync service; a remote is optional, for backup.

Leave the `_system/` configs (clients, labels, domain masters, policies) as the template has them: the onboarding conversation changes them through proposals you approve (see the quick start, step 7). Hand edits still work, and are validated the same way. Check the core vault:

```bash
uv run pv-memory vault-check /data/stores/mem-core
```

A clean run prints `0 findings, 0 errors`. Any error names its layer (`backend` or `records`), where it is, and what to fix. Keep the template's `.gitignore`, or the equivalent exclusion in your sync service: plugin data files can hold credentials.

## 3a. Files mode: connect your sync service

Point your sync service at `/data/stores/mem-core` and `/data/stores/mem-episodes`, and sync mem-episodes only to devices that need it. Run one sync service per folder; two sync systems on the same files will fight.

## 3b. Git mode: connect the remotes

1. Create a private repo for mem-core and one for mem-episodes on any Git host that supports per-repo deploy keys. Optionally create one for mem-system, for backup.
2. Generate one SSH deploy key per repo. Phase 0 only pulls, so a read-only key is enough; Phase 2 needs write access. Store each private key as a container secret, never in a repo or image. pv-memory runs the `git` command with no SSH settings of its own, so tell each clone which key to use, as in step 4.
3. Initialize each seeded folder, commit, add the remote and push:

```bash
cd /data/stores/mem-core
git init -b main && git add . && git commit -m "Seed from pv-memory templates"
git remote add origin <your mem-core repo URL>
git push -u origin main
```

4. Point each clone at its deploy key and a pinned host key, so the watcher's fetches authenticate as that repo alone:

```bash
git -C /data/stores/mem-core config core.sshCommand \
  "ssh -i /run/secrets/mem_core_deploy_key -o IdentitiesOnly=yes -o UserKnownHostsFile=/run/secrets/known_hosts"
```

pv-memory follows the remote's `main` branch, and uses each clone's own remote.

The server only fast-forwards. If its clone has diverged from the remote, the watcher logs a failed pass and leaves the files alone until someone resolves it.

## 3c. Encrypted mode: connect a Fit-encrypted remote

Use encrypted mode when your devices sync the vault with the [Fit](https://github.com/joshuakto/fit) plugin and have its encryption password set. pv-memory reads and writes the same remote in the same format, so Fit devices and the server work on one repo.

### How encrypted mode works

The remote never holds plain text. Each file's path and contents are encrypted on the device before Fit pushes them, and pv-memory decrypts them on the server:

1. pv-memory keeps a bare clone of the encrypted remote at `<vault folder>/.pv-memory/remote.git`. Nothing is checked out there.
2. Every 2 minutes the watcher fetches. When the remote has moved, it decrypts each file's path and contents and writes the plain files into the vault folder, where the rest of pv-memory reads them as in any other mode.
3. It records what it wrote, and the commit it came from, in `.pv-memory/manifest.json`. Only files listed there are ever removed: a file deleted on a device is deleted from the folder on the next pass, and files you add to the folder yourself are left alone, unless the remote has a file at the same path, which overwrites it. That is why the vault folder should start empty.
4. From Phase 2, pv-memory's own changes go the other way: encrypted in the same format, committed to the bare clone and pushed. Files it creates are named by record id alone, so subjects and predicates stay out of the encrypted names.

The vault folder holds decrypted notes, so it must stay on the server's own data volume. Do not point a sync service at it.

### Compatibility with Fit

Encrypted mode follows Fit's `src/encryption.ts` byte for byte, and the test suite checks it against values produced by Fit's own method:

- **Key:** PBKDF2-HMAC-SHA256 of the password, with Fit's fixed salt and 100,000 iterations, giving an AES-256-GCM key.
- **Contents:** each file is base64-encoded, then encrypted with a random 12-byte IV. The stored file is the IV, then the ciphertext and tag.
- **Paths:** each folder and file name is encrypted on its own with an all-zero IV and stored as unpadded base64url, so a path keeps its folder structure.

A password set to the empty string means "no encryption" in Fit; pv-memory refuses to start encrypted mode without a password instead, and git mode is the choice for an unencrypted remote.

Know what this format protects. The Git host cannot read your notes' contents. It can work out file and folder names, because every name is encrypted with the same key and IV, so one known name reveals others. Anyone who can write to the repo can also plant files that decrypt. Treat the remote as cloud storage either way: under the design's residency rules it counts as cloud. These are properties of Fit's format; pv-memory keeps them so that Fit devices can read what it writes.

### Set it up

1. Put the password in a file, the same one your Fit devices use, and mount it as a container secret. Set `PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE` to its path. A trailing newline is ignored.
2. Set `PV_MEMORY_OBSIDIAN_SYNC=encrypted`.
3. Make a bare clone inside an empty vault folder. Do not use a normal clone: its files have encrypted names. Then point it at its deploy key, as in git mode (3b, step 4):

```bash
mkdir -p /data/stores/mem-core
git clone --bare <your mem-core repo URL> /data/stores/mem-core/.pv-memory/remote.git
git --git-dir /data/stores/mem-core/.pv-memory/remote.git config core.sshCommand \
  "ssh -i /run/secrets/mem_core_deploy_key -o IdentitiesOnly=yes -o UserKnownHostsFile=/run/secrets/known_hosts"
```

4. Run one pass to decrypt, then check the result:

```bash
uv run pv-memory watch --once /data/stores/mem-core
uv run pv-memory vault-check /data/stores/mem-core
```

If the password decrypts nothing, the pass is refused and nothing is written. A path that would decrypt to somewhere outside the vault folder is skipped. pv-memory follows the remote's `main` branch.

To seed a new encrypted remote from the templates, the files must be encrypted before they are pushed, because Fit devices only read encrypted files. pv-memory has no seeding command yet.

## 4. Start the scheduler

```bash
uv run pv-memory schedule /data/stores/mem-core /data/stores/mem-episodes
```

The scheduler runs the watcher below every 2 minutes and the flusher every 15 seconds. The flusher is the only process that writes the vaults: it carries the write tools' changes from the write-ahead log to each vault as one changeset per flush (5 minutes or 20 operations by default; see `committer` in `_system/policies.md`), committing and pushing them in git and encrypted modes, and records each changeset in mem-system at `PV_MEMORY_SYSTEM_STORE`. The core store comes first. `pv-memory watch` still runs the watcher alone, with no flusher, for checking sync before you turn on writes.

Don't open the SQLite files on the data volume (`wal.sqlite`, `index.sqlite`, `journal.sqlite`) from the Docker host while the containers run. Docker Desktop's file sharing doesn't carry SQLite's locks or shared memory between the host and the containers, so a host-side reader can reset the write-ahead log under them. Inspect them from inside a container instead, for example `docker exec <container> python -c ...`.

Watch only the vaults other devices edit; mem-system is written by pv-memory alone. At start it logs each vault it watches and where its search index lives, and says when its first pass is done; after that it is quiet until a change arrives. Every 2 minutes it brings each vault up to date, logs a `sync lag` line for each change it sees, with the change's time and how long it took to arrive, and updates the search index from the vault's changes:

- **Git and encrypted modes:** one line per new commit, timed from the commit. In encrypted mode the first pass only decrypts.
- **Files mode:** one line per changed note, timed from the file's modification time. The first pass only records a baseline.

The index is a cache: the first pass builds it in full, later passes apply each vault's changes, and deleting `index.sqlite` only makes the next pass rebuild it. Set `PV_MEMORY_DATA_DIR` (the index goes in `index.sqlite` there) or `PV_MEMORY_INDEX`; with neither, the index lives in memory and is rebuilt at each start. A note holding a secret, such as an API key, or a record missing a required field is left out of the index and logged by record id and rule, never with the secret. The index also caches each vault's `_system` configs, so an edit to `authorities.md` (a new domain, say) takes effect at the next pass without a restart; an edit that fails the config schema is logged and the last valid copy stays in use.

Vector search is optional. With `PV_MEMORY_EMBEDDER=none`, the default, recall finds candidates by full-text search and entity links. With `PV_MEMORY_EMBEDDER=fastembed`, a local model on the server host also embeds each statement and question; install it with `uv sync --extra fastembed`, or build the image with `PV_MEMORY_EXTRAS=fastembed`. `PV_MEMORY_EMBED_MODEL` picks the model (default `BAAI/bge-small-en-v1.5`). Its weights download once from Hugging Face into `PV_MEMORY_EMBED_CACHE` (default `models/` in `PV_MEMORY_DATA_DIR`); on a host without internet access, copy that folder there first. The index remembers which embedder built its vectors, so changing the embedder or model re-embeds every record when the index next opens.

Recall keeps an access journal, `journal.sqlite` in `PV_MEMORY_DATA_DIR` (in memory without it): which items each client was shown and which it reported using. Unlike the index it is not a cache, so keep it with the volume's backups.

`--once` runs a single pass and exits, which is useful in git and encrypted modes while testing.

With Docker, the example compose files in `deploy/` run the watcher in the scheduler container, on `/data/stores/mem-core` and `/data/stores/mem-episodes`; remove mem-episodes from its command if you have none. Start the files you need for your mode:

| Mode | Compose files | Secrets in `deploy/secrets/` |
| --- | --- | --- |
| Files | `docker-compose.yml` | None |
| Git | `docker-compose.yml`, `docker-compose.git.yml` | `mem_core_deploy_key`, `mem_episodes_deploy_key`, `known_hosts` |
| Encrypted | `docker-compose.yml`, `docker-compose.git.yml`, `docker-compose.encrypted.yml` | As git mode, plus `encryption_password` |

```bash
cd deploy
docker compose -f docker-compose.yml -f docker-compose.git.yml -f docker-compose.encrypted.yml up -d
```

Before starting, give the server its bearer tokens (ADR-020). Every request except `GET /healthz` must carry `Authorization: Bearer <token>`, and the server refuses to start without at least one token:

1. Copy `config/pv-memory.example.yaml` to `config/pv-memory.yaml` at the repo root (it is git-ignored; the compose file mounts it read-only into the server).
2. Run `uv run pv-memory hash-token` once per token. Put each `sha256:` line in the file and give the `token:` value to whatever connects: a client directly, or the gateway in front of pv-memory.
3. List in each token's `clients` the client names a call with it may claim. One gateway per client: one token per client, listing that client. A shared gateway: one token listing every client it carries.

A client still names itself (`memory_context`'s `client`); a call whose token does not list that name is refused with `token_allows_client`. pv-memory does no OAuth; a gateway that signs users in sends pv-memory one of these tokens. The file holds hashes, not tokens, but it says which clients each token allows, so keep it off the vaults.

Only the scheduler gets the secrets; the server reads the vault folders and needs none. Compose mounts each secret at `/run/secrets/<name>` with the host file's owner and mode, and the image runs as user 10001, so make each file readable by that user only (`chown 10001` and `chmod 0400` on the host): SSH refuses a key that others can read. The overlays set the sync mode for the scheduler; set the same mode in `.env` so command-line tools such as `vault-check` agree.

## 5. Dashboards (optional)

The backend ships four Obsidian Bases dashboards: current claims, needs review, changed this week and broken references. Nothing in pv-memory depends on them. To use them, copy them into the core vault:

```bash
mkdir -p /data/stores/mem-core/_system/dashboards
cp src/pv_memory/storage/backends/obsidian/dashboards/*.base /data/stores/mem-core/_system/dashboards/
```

Open each one once on each device. Bases syntax can change between Obsidian releases, and the project's tests only check their structure.

## 6. Measure the Phase 0 gate

The gate is: an edit made on a mobile device is visible on the server within 15 minutes, three times out of three.

1. On the mobile device, edit a note in mem-core and write down the time.
2. Let the device sync as configured; do not sync by hand.
3. Find the watcher's `sync lag` line for that change and note the log line's timestamp.
4. The result is the log timestamp minus the time you wrote down. In files mode, use your noted time, not the lag the line reports: a file's modification time is when the sync service wrote it on the server, not when you edited it.
5. Repeat three times, at different times of day.

Record each result with its date, device, edit time, log time and difference. The gate is met only if all three arrive within 15 minutes. The project's own Phase 0 record, `openspec/changes/archive/2026-11-13-add-vault-foundation/gate.md`, shows the format.

## 7. Security considerations

The vaults are your memory, so everything that can read or change them deserves the same care as the data itself. pv-memory secures its own side: it authorizes every tool call, scrubs secrets from what it stores, and refuses unsafe paths. Securing the sync channel, the remote, the host and the credentials is each deployment's job. Check the lists below for every mode you use.

### Every mode

- **The data volume holds plain notes.** pv-memory reads decrypted Markdown from the vault folders in every mode, including encrypted mode, and its search index (`index.sqlite`) holds the same text. The access journal (`journal.sqlite`) holds record ids and client names, not note text. Limit access to the volume to pv-memory's containers, use disk encryption on the host, and treat backups and snapshots of the volume as copies of your memory: encrypt them, and limit who can restore them.
- **Secrets are files, never values.** Deploy keys, tokens and the encryption password go in container secrets (file mounts, such as Compose `secrets:`), readable only by the container's user (mode `0400`). Settings such as `PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE` name the file, never the secret itself. Keep secrets out of images, repos, `.env` values, shell history, logs and vault content.
- **Keep plugin data out of sync.** Obsidian plugins keep their settings in `.obsidian/plugins/*/data.json`, which can hold credentials, sync tokens or passwords. Keep the template's `.gitignore` in git modes, and set the same exclusion in any sync service in files mode.
- **mem-system stays on the server.** It needs no sync. If you add a backup remote, secure it as a git-mode remote (below).
- **Expose the server deliberately.** The example compose file binds to loopback only. Reaching pv-memory from outside the host goes through your own gateway or proxy, with its own authentication, and every request still needs one of pv-memory's bearer tokens (ADR-020).
- **Treat tokens as secrets.** A token lets any client it lists read and write as that client. Give each gateway or client its own token where you can, store tokens in the gateway's or client's secret store, and replace a leaked token by removing its hash from `config/pv-memory.yaml` and restarting the server.

### Files mode

pv-memory does no syncing in files mode, so the security of syncing across devices is entirely the chosen service's. If you want the vault on other devices, read that service's security documentation carefully before connecting it, and check at least:

- **Where the data goes.** A service that stores or relays files off the server host makes your residency cloud, and files mode is already limited to General labels until ADR-011 decides otherwise.
- **Who can read it.** Is it encrypted in transit and at rest, and is it end to end, or can the provider read your notes? Who holds the keys, and what happens if you lose them?
- **The account.** Use a strong, unique password and two-factor authentication on the sync account. The credentials a sidecar uses, such as an Obsidian Headless login, are secrets: store them as container secrets, run the sidecar in its own container, and mount only the vault folders it syncs, never mem-system, the secrets or other volumes.
- **Copies it keeps.** Version history, trash and provider backups keep notes pv-memory cannot purge. That is why files mode declares `purge: best_effort`.
- **What it syncs.** Exclude `.obsidian/plugins/*/data.json` and `.pv-memory/`. Run one sync service per folder; two will fight and can lose edits.
- **Every device is a full copy.** Each synced device holds the vault in plain text. Lock and encrypt devices, sync mem-episodes only to devices that need it, and remove a lost device from the service.
- **Community plugins run with full access.** A sync plugin, and any other plugin on a synced device or on a desktop app that does the syncing, can read the whole vault and reach the network. Install only plugins you trust, keep them updated, and treat a machine running the desktop app as part of the server's trust boundary.

### Git mode

- **Secure the remote.** Use a private repo per vault, with as few collaborators as possible and two-factor authentication on every account that can reach it. Review apps, integrations, CI and webhooks that the host lets read the repo. Turn off forking, and do not make the repo public. Protect `main` against force pushes, lifting the protection only for a hard-purge window.
- **Secure the server's authentication to the remote.** Give the server one SSH deploy key per repo, never a personal SSH key or account-wide token that reaches every repo you own. Keep keys read-only until Phase 2 needs to push. Store each private key as a container secret. Pin the host's SSH key in a `known_hosts` file instead of turning off host-key checking, so a spoofed host cannot collect pushes. Rotate a key you suspect has leaked, and remove keys you no longer use.
- **If you must use HTTPS tokens,** use a fine-grained token limited to the one repo, with the narrowest permissions and an expiry date, stored as a container secret. Never put a token in a remote URL: it lands in `.git/config`, process lists and logs.
- **Device credentials count too.** Every device's Git client holds credentials that can read, and usually rewrite, the vault's history. Scope them to the vault repos and revoke them when a device is lost.
- **The host can read everything.** In git mode the remote holds your notes in plain text, so a hosted remote is cloud residency. Use encrypted mode if that is not acceptable.
- **History keeps everything.** Forgetting removes a note from the live vault, not from Git history. Only a hard purge rewrites history, and the host may keep cached copies until its support removes them.

### Encrypted mode

Everything under git mode applies: encryption protects contents, not access, so the remote and the deploy keys still need securing. In addition:

- **Secure the password file.** Store it as a container secret, mode `0400`, never as an environment value, in `.env`, in a repo or in a log. Create it without leaving the password in shell history, for example with an editor or `read -rs`. A trailing newline is ignored.
- **Choose a strong password.** Fit's format uses one fixed salt for every user, so an attacker can test a guessed password against every Fit-encrypted repo at once. Use a long, random password from a password manager, and do not reuse it.
- **The server is the plain-text side.** The server holds the password and the decrypted vault folder, so it needs the same protection as an unencrypted vault. Never point a sync service at the decrypted folder.
- **Every Fit device holds the password** in its plugin settings. Protect those devices as you would the server, and keep plugin data out of any sync.
- **Names leak, and writers can forge.** The Git host cannot read contents, but it can work out file and folder names, and anyone who can push to the repo can plant files that decrypt. pv-memory names the files it creates by record id alone, and skips any path that would leave the vault folder.
- **Changing the password does not protect old history.** Fit's format has no key rotation. Re-encrypting under a new password leaves every old commit readable with the old one, so treat a leaked password as a leak of the whole history, and hard-purge or recreate the repo if that matters.

