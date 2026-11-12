# Setting up stores and devices (obsidian-git backend)

This guide sets up the three Git repos the obsidian-git backend uses, a server-side clone for pv-memory, and Obsidian on a desktop and a mobile device. It names no hosting provider; any Git host with private repos and per-repo deploy keys works. Design sections: Obsidian backend (repository topology, device sync); Storage backends (logical stores and tiering).

## 1. Create the repos

Create three **private** repos on your Git host and seed each from this repo's templates:

| Repo | Seed from | Synced to |
| --- | --- | --- |
| mem-core | `vault-templates/mem-core` | Every device, including mobile |
| mem-episodes | `vault-templates/mem-episodes` | Desktop devices only |
| mem-system | `vault-templates/mem-system` | The server only |

```bash
cp -R vault-templates/mem-core ~/stores/mem-core
cd ~/stores/mem-core
git init -b main && git add . && git commit -m "Seed from pv-memory templates"
git remote add origin <your mem-core repo URL>
git push -u origin main
```

Repeat for mem-episodes and mem-system. Before your first push, open `_system/scopes.md` and `_system/authorities.md` and set the clients and domain masters your deployment uses. Then check the store:

```bash
uv run pv-memory vault-check ~/stores/mem-core
```

A clean run prints `0 findings, 0 errors`. Any error names its layer (`backend` or `records`), where it is, and what to fix.

## 2. Server clone

pv-memory reads each store from a clone on the server's data volume and fetches every 2 minutes.

1. Generate one SSH deploy key per repo. Phase 0 only fetches, so a read-only key is enough; Phase 2 needs write access.
2. Store each private key as a container secret, never in a repo or image.
3. Set `PV_MEMORY_CORE_REPO`, `PV_MEMORY_EPISODES_REPO` and `PV_MEMORY_SYSTEM_REPO` in `.env` to the three repo URLs (see `.env.example`), and clone each repo into the data volume.

The watcher logs a `sync lag` line for every commit it sees, with the seconds between the commit and the fetch that found it.

## 3. Desktop

1. Clone mem-core and mem-episodes over SSH, ideally with your key in an SSH agent.
2. In Obsidian, open each clone as its own vault. Obsidian links cannot cross vaults, so episodes stay separate by design.
3. Install the community **Obsidian Git** plugin in each vault and set it to:
   - pull when Obsidian opens, and every 10 minutes;
   - commit and sync automatically after about 5 minutes without edits.
4. Keep `.gitignore` from the template. It excludes workspace files, caches, the trash and plugin data files, which can hold credentials.

## 4. Mobile

Mobile devices sync mem-core only. Which Git client to use is an open decision (ADR-005), so both options are described here.

**Option A: a dedicated Git app** (for example Working Copy on iOS)

1. Clone mem-core over HTTPS with a fine-grained token scoped to that repo alone.
2. Expose the clone to Obsidian through the app's folder linking, and open it as a vault.
3. Pull when you open Obsidian; commit and push when you close it or every 15 minutes. Most Git apps can automate this with the device's shortcuts or automation feature.

**Option B: the Obsidian Git plugin on the device**

1. Install the plugin and clone mem-core over HTTPS with a fine-grained token scoped to that repo alone. The mobile build has no SSH.
2. Pull on open; commit and push on close or every 15 minutes.
3. The plugin's mobile build uses isomorphic-git, which is memory-limited and has no rebase strategy. It works while mem-core stays small; watch for failures as the store grows.

For either option:

- Keep the vault in Obsidian's local storage, not a cloud-synced folder, so two sync systems never fight over the same files.
- Never put mem-episodes on a mobile device. It grows fastest and is read rarely.

## 5. Dashboards (optional)

The backend ships four Obsidian Bases dashboards: current claims, needs review, changed this week and broken references. Nothing in pv-memory depends on them. To use them, copy them into the vault and commit:

```bash
mkdir -p ~/stores/mem-core/_system/dashboards
cp src/pv_memory/storage/backends/obsidian_git/dashboards/*.base ~/stores/mem-core/_system/dashboards/
```

Open each one once on each device. Bases syntax can change between Obsidian releases, and the project's tests only check their structure.

## 6. Measure the Phase 0 gate

The gate is: an edit made on a mobile device is visible in the server clone within 15 minutes, three times out of three.

1. On the mobile device, edit a note in mem-core and note the time.
2. Let the device sync as configured; do not push by hand.
3. Read the server's watcher log for the `sync lag` line naming that commit, and record the time it appeared.
4. Repeat three times, at different times of day.

Record the three results in `openspec/changes/add-vault-foundation/gate.md`. The gate is met only if all three arrive within 15 minutes.
