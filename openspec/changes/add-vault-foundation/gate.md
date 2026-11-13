# Gate: add-vault-foundation (Phase 0)

**Gate:** an edit made on a mobile device is visible on the server within 15 minutes, three times out of three (`SPEC.md`, Phase 0).

**Status:** met. 3 of 3 mobile measurements arrived within 15 minutes, and the user accepted the results on 2026-11-13 (see Verdict).

## Setup

| | |
| --- | --- |
| Sync mode | Encrypted (`PV_MEMORY_OBSIDIAN_SYNC=encrypted`), Fit-compatible |
| mem-core | `data/stores/memory-vault`: a bare clone in `.pv-memory/remote.git`, decrypted into the folder, seeded from `vault-templates/mem-core` |
| mem-episodes | `data/stores/mem-episodes`: encrypted mode, a separate private remote seeded from `vault-templates/mem-episodes`, decrypted by the watcher on 2026-11-13 |
| mem-system | `data/stores/mem-system`: a local Git repo seeded from `vault-templates/mem-system`, no remote |
| Watcher | `pv-memory watch`, every 2 minutes, run with `./data/try-watch.sh encrypted data/stores/memory-vault` |
| Device sync | Fit plugin, automatic check every 1 minute on the mobile device and every 5 minutes on the desktop |
| Preflight | First pass decrypted the vault; `vault-check` reported 0 findings, 0 errors |

## Method

Per `docs/setup-obsidian.md`, section 6:

1. Edit a note in the vault on the mobile device and note the time.
2. Let Fit sync on its own schedule; do not sync by hand.
3. Find the watcher's `sync lag` line for that commit.
4. Elapsed time = the log line's timestamp minus the noted edit time. The lag the line reports is measured from Fit's commit, so it leaves out the time before Fit commits.
5. Repeat three times, at different times of day.

Edit times were noted to the minute, so each elapsed time can be up to a minute shorter than shown.

## Results

| # | Date | Device | Edit noted | Watcher saw it | Commit | Reported lag | Elapsed | Within 15 min | Counts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| – | 2026-11-13 | Desktop (Obsidian app) | 10:32 | 10:35:52 | `63e846f` | 121.7 s | ≤ 3 m 52 s | Yes | No: not a mobile device; kept as a trial |
| 1 | 2026-11-13 | Mobile | 10:42 | 10:43:57 | `56c6125` | 64.2 s | ≤ 1 m 57 s | Yes | Yes |
| 2 | 2026-11-13 | Mobile, app closed before it synced | 10:48 (new note) | 10:54:03 | `683c44f` | 96.1 s | ≤ 6 m 3 s | Yes | Yes, with the note below |
| 3 | 2026-11-13 | Mobile, app left open | Not noted; after reopening at 10:52 | 10:54:03 | `6644e32` | 36.1 s | ≤ 2 m 3 s | Yes | Yes |

### Notes on measurements 2 and 3

- **Measurement 2 tested an interrupted sync.** The note was created at 10:48, and the app was closed straight away, before Fit could sync. Nothing reached the remote while the app was closed. When the app was reopened at 10:52, Fit synced at once and committed at about 10:52:27 (10:54:03 minus 96.1 s). The edit arrived within 15 minutes only because the app was reopened. While the app is closed, a mobile edit does not sync at all, so there is no bound on its delay.
- **Measurement 3 edited the same note** with the app left open after reopening. Its edit time was not noted. It came after the 10:52 reopen, which bounds the elapsed time at 2 m 3 s. Fit committed it at about 10:53:27 (10:54:03 minus 36.1 s).
- **One watcher pass saw both commits.** It logged two lag lines, one per commit, at the same timestamp.

## Watcher log

```text
--- first pass: decrypting into data/stores/memory-vault
--- vault-check (findings are expected for a vault not seeded from vault-templates/)
0 findings, 0 errors
--- watching data/stores/memory-vault in encrypted mode; Ctrl-C to stop
2026-11-13 10:35:52,719 pv_memory.watcher sync lag 121.7s for 63e846f32ef02df9cc9b28f090be567985992ac5 in data/stores/memory-vault
2026-11-13 10:43:57,245 pv_memory.watcher sync lag 64.2s for 56c612532c8618e6c777569475c877263bd59359 in data/stores/memory-vault
2026-11-13 10:54:03,082 pv_memory.watcher sync lag 96.1s for 683c44f7c3a3e65464cb15549795b0c0450be1d6 in data/stores/memory-vault
2026-11-13 10:54:03,082 pv_memory.watcher sync lag 36.1s for 6644e3243321ae11423fdddd9ca98ce31b130af7 in data/stores/memory-vault
```

## Verdict

- **The gate metric in `SPEC.md`:** three of three mobile edits arrived within 15 minutes. The longest took up to 6 m 3 s.
- **Open points, accepted below:**
  - **Times of day:** the method asks for edits at different times of day. All three were made between 10:42 and 10:53 on one morning.
  - **The interrupted sync:** measurement 2 arrived in time only because the app was reopened. While the Fit app is closed on the mobile device, edits do not sync.
- **Task 13:** the mem-episodes and mem-system vaults were created from `vault-templates/` on 2026-11-13.

**Gate met.** On 2026-11-13 the user accepted these three measurements as meeting the gate, including the single time window and the interrupted sync in measurement 2. A mobile edit is expected to wait while the Fit app is closed on the device.
