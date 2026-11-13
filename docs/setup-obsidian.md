# Setting up the Obsidian backend

This guide sets up the three vaults the obsidian backend uses on the server, in any of its three sync modes, and measures the Phase 0 gate. How the vaults reach your own devices is your choice of sync service or Git client; this guide covers only the server side. Design sections: Obsidian backend (vault topology, sync modes); Storage backends (logical stores and tiering). Decision: ADR-005.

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

mem-system is a local Git repo in both modes, because pv-memory's ledger is its commit history. It needs no sync service; a remote is optional, for backup.

Before the vaults go anywhere, open `mem-core/_system/scopes.md` and `mem-core/_system/authorities.md` and set the clients and domain masters your deployment uses. Then check the core vault:

```bash
uv run pv-memory vault-check /data/stores/mem-core
```

A clean run prints `0 findings, 0 errors`. Any error names its layer (`backend` or `records`), where it is, and what to fix. Keep the template's `.gitignore`, or the equivalent exclusion in your sync service: plugin data files can hold credentials.

## 3a. Files mode: connect your sync service

Point your sync service at `/data/stores/mem-core` and `/data/stores/mem-episodes`, and sync mem-episodes only to devices that need it. Run one sync service per folder; two sync systems on the same files will fight.

## 3b. Git mode: connect the remotes

1. Create a private repo for mem-core and one for mem-episodes on any Git host that supports per-repo deploy keys. Optionally create one for mem-system, for backup.
2. Generate one SSH deploy key per repo. Phase 0 only pulls, so a read-only key is enough; Phase 2 needs write access. Store each private key as a container secret, never in a repo or image.
3. Initialize each seeded folder, commit, add the remote and push:

```bash
cd /data/stores/mem-core
git init -b main && git add . && git commit -m "Seed from pv-memory templates"
git remote add origin <your mem-core repo URL>
git push -u origin main
```

4. Set `PV_MEMORY_CORE_REPO` and `PV_MEMORY_EPISODES_REPO` in `.env` (see `.env.example`).

The server only fast-forwards. If its clone has diverged from the remote, the watcher logs a failed pass and leaves the files alone until someone resolves it.

## 3c. Encrypted mode: connect a Fit-encrypted remote

Use encrypted mode when your devices sync the vault with the [Fit](https://github.com/joshuakto/fit) plugin and have its encryption password set. pv-memory reads and writes the same remote in the same format, so Fit devices and the server work on one repo.

### How encrypted mode works

The remote never holds plain text. Each file's path and contents are encrypted on the device before Fit pushes them, and pv-memory decrypts them on the server:

1. pv-memory keeps a bare clone of the encrypted remote at `<vault folder>/.pv-memory/remote.git`. Nothing is checked out there.
2. Every 2 minutes the watcher fetches. When the remote has moved, it decrypts each file's path and contents and writes the plain files into the vault folder, where the rest of pv-memory reads them as in any other mode.
3. It records what it wrote, and the commit it came from, in `.pv-memory/manifest.json`. Only files listed there are ever replaced or removed, so nothing else in the folder is touched. A file deleted on a device is deleted from the folder on the next pass.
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
3. Make a bare clone inside an empty vault folder. Do not use a normal clone: its files have encrypted names.

```bash
mkdir -p /data/stores/mem-core
git clone --bare <your mem-core repo URL> /data/stores/mem-core/.pv-memory/remote.git
```

4. Run one pass to decrypt, then check the result:

```bash
uv run pv-memory watch --once /data/stores/mem-core
uv run pv-memory vault-check /data/stores/mem-core
```

If the password decrypts nothing, the pass is refused and nothing is written. A path that would decrypt to somewhere outside the vault folder is skipped. Deploy keys work as in git mode (3b).

To seed a new encrypted remote from the templates, the files must be encrypted before they are pushed, because Fit devices only read encrypted files. pv-memory has no seeding command yet.

## 4. Start the watcher

```bash
uv run pv-memory watch /data/stores/mem-core /data/stores/mem-episodes
```

Watch only the vaults other devices edit; mem-system is written by pv-memory alone. Every 2 minutes it brings each vault up to date and logs a `sync lag` line for each change it sees, with the change's time and how long it took to arrive:

- **Git and encrypted modes:** one line per new commit, timed from the commit. In encrypted mode the first pass only decrypts.
- **Files mode:** one line per changed note, timed from the file's modification time. The first pass only records a baseline.

Keep it running with whatever your host uses for long-running processes; the example compose file does not start it. `--once` runs a single pass and exits, which is useful in git and encrypted modes while testing.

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

Record the three results in `openspec/changes/add-vault-foundation/gate.md`. The gate is met only if all three arrive within 15 minutes.
