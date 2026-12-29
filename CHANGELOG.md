# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.6.3] - 2026-12-29

### Changed

- Dev dependency: ruff moves from 0.17.6 to 0.17.7 (#75).

## [0.6.2] - 2026-12-22

### Changed

- cryptography moves from 51.0.0 to 51.0.1 (#73). This fixes two Fernet regressions from 51.0.0.
- Dev dependency: types-pyyaml moves from 6.0.12.20261122 to 6.0.12.20261206 (#72).
- The `add-entity-aliases` OpenSpec change is archived after its live test (#45, #71).

## [0.6.1] - 2026-12-18

### Added

- A second published image, `ghcr.io/happycynic/pv-memory:<version>-fastembed` (and `latest-fastembed`), with
  the fastembed extra: the server matches names with the cross-encoder canonicalizer by default and can use the
  fastembed embedder. Release notes give its digest beside the main image's.

## [0.6.0] - 2026-12-17

### Added

- The access journal can be rebuilt ([#24](https://github.com/HappyCynic/pv-memory/issues/24)). Feedback notes are
  now copied to mem-system beside the access events, and the scheduler reloads the journal from those copies at
  start when it is behind them, so recall ranks as before after a data volume is replaced.
  `pv-memory journal-rebuild` does it by hand. With `PV_MEMORY_SYSTEM_REPO` set, a missing mem-system is cloned from
  that backup remote. Context handles and handoff checkpoints are not kept.

### Changed

- The server runs on Python 3.14 ([#32](https://github.com/HappyCynic/pv-memory/issues/32)): the image
  (`python:3.14-slim`), CI and the dev container (`devcontainers/python:3-3.14-trixie`) move together, and the
  package requires Python 3.14 or later. The dev container's Node feature moves to its 2.x line (#35).

## [0.5.0] - 2026-12-17

### Added

- `memory_supersede` takes an optional `statement`, the corrected fact as one sentence
  ([#31](https://github.com/HappyCynic/pv-memory/issues/31)), so a correction no longer recalls as a joined line
  such as "jane doe trip shanghai seoul flight not on the July 10 flight".
- Reference labels where references are read ([#54](https://github.com/HappyCynic/pv-memory/issues/54)). A
  drafted note's review item lists what the note cites, and recall, search and context return one `references`
  map from each cited reference to its domain and label, each listed once and counted in recall's budget. The
  master's own id is still returned only by `memory_get`.

### Changed

- Generated instructions are shorter and keep every rule
  ([#57](https://github.com/HappyCynic/pv-memory/issues/57)): a client with every write kind and twelve domains now
  fits the 1,500-character budget with room for a pinned constraint. Domains are listed as "calendar, contacts →
  pim-server". Re-paste each client's instructions after upgrading.
- A refused configuration key now shows a valid path, such as "did you mean authorities/domains/x?", and the
  onboarding guide has one example per configuration ([#40](https://github.com/HappyCynic/pv-memory/issues/40)).
- A call with the wrong client name is told the right one when its token allows only one, or to ask you when it
  allows several ([#41](https://github.com/HappyCynic/pv-memory/issues/41)).

### Fixed

- A configuration proposal with two relabels into the same label listed every record under both
  ([#29](https://github.com/HappyCynic/pv-memory/issues/29)); each now lists its own.

## [0.4.0] - 2026-12-17

### Changed

- A canonicalizer no longer merges near-miss names on its own
  ([#45](https://github.com/HappyCynic/pv-memory/issues/45), ADR-019 amended). A fact about "Jon Doe" that the
  model matches to John Doe is stored under Jon Doe, and `memory_review` asks you whether they are the same
  (kind `alias`). Approving adds the alias to John Doe's note and joins their facts; rejecting keeps them apart.

### Added

- Entity notes in `10-semantic/entities/` are read as entities, and their Obsidian `aliases` attach facts written
  under another name to them, with no model involved.

## [0.3.0] - 2026-12-17

### Added

- Authority domains can list the `clients` that reach their master
  ([#38](https://github.com/HappyCynic/pv-memory/issues/38)). A work client now gets hints, a context summary and
  instructions for its own calendar and mail servers only, and a blocked write names its own master. When more
  than one of a client's domains block a write, the receipt lists a hint for each (`authorities`).
- References ([#43](https://github.com/HappyCynic/pv-memory/issues/43)). A fact, or a drafted inbox note, can cite
  the record another server masters that it came from, such as a meeting or a message (`references`). Memory keeps
  only a pointer and a label; facts recorded from a drafted note cite what the note cites, and `memory_get` with
  `include: ["references"]` returns the master's id. A blocked write now says the record can be cited instead.

### Fixed

- A domain's `notes` now reach clients in its authority hints and context summary even when it has read tools
  ([#39](https://github.com/HappyCynic/pv-memory/issues/39)).

## [0.2.0] - 2026-12-16

### Added

- Drafted inbox notes ([#42](https://github.com/HappyCynic/pv-memory/issues/42)). A client allowed the new
  `inbox_draft` write kind can file candidate facts from a document or transcript as an inbox note marked
  `drafted_by` (`memory_draft_note`). Facts recorded from a drafted note are held until you approve the note;
  they are never stored as your own words.
- Every fact recorded from an inbox note cites the note, and `memory_why` shows it. `memory_review` lists the
  facts recorded from each note, with whether approving would keep them.

### Changed

- Approving or rejecting an inbox note now moves it to `_inbox/_settled/<year>/`, so the inbox holds only open
  notes. Its id is pinned in its front matter, so the facts that cite it keep their link.
- Rejecting an inbox note withdraws the facts recorded from it, including from notes you wrote yourself, and
  restores what they had replaced. Approving a note rejects the facts whose lines you removed before approving.
- A note moved within the vault is read as moved, not deleted and re-added.
- `vault-check` reports two notes that carry the same id.
- Dependency update: cryptography 50.0.2 → 51.0.0
  ([#37](https://github.com/HappyCynic/pv-memory/pull/37)). The image's cryptography wheels now bundle
  OpenSSL 4.1.1; Fit encryption (AES-GCM, PBKDF2, SHA-256) is unchanged.
- The Claude Code plugin's install steps say to set `PV_MEMORY_CLIENT` when the client is not named
  `claude-code` ([#47](https://github.com/HappyCynic/pv-memory/pull/47)).
- CI: setup-uv 10.4.0 → 10.4.1 ([#36](https://github.com/HappyCynic/pv-memory/pull/36)), and the image build
  pulls Docker Hub images through `mirror.gcr.io` to avoid rate limits.

## [0.1.2] - 2026-12-15

### Changed

- Dependency updates: pydantic 2.14.3 → 2.14.4
  ([#22](https://github.com/HappyCynic/pv-memory/pull/22)), PyYAML 6.0.3 → 6.0.4
  ([#23](https://github.com/HappyCynic/pv-memory/pull/23)) and filelock 4.2.10 → 4.3.0
  ([#10](https://github.com/HappyCynic/pv-memory/pull/10)).
- Development tools: ruff 0.17.4 → 0.17.6 and types-PyYAML 6.0.12.20261111 →
  6.0.12.20261122 ([#21](https://github.com/HappyCynic/pv-memory/pull/21)).

### Fixed

- Tool calls no longer fail with "database is locked" while the scheduler writes a burst of
  changes: the search index and the access journal, which the server and the scheduler share,
  now use SQLite's WAL mode and a 30-second busy timeout, as the write-ahead log already did
  ([#28](https://github.com/HappyCynic/pv-memory/issues/28)).

## [0.1.1] - 2026-12-15

### Fixed

- The container image now has a passwd entry for its runtime user (uid 10001), so git and
  encrypted sync modes can reach SSH remotes; before, ssh exited with "No user exists for
  uid 10001" ([#25](https://github.com/HappyCynic/pv-memory/issues/25)). The image's
  default group is now 10001 as well.

## [0.1.0] - 2026-12-14

First public version. pv-memory is early: interfaces may change before 1.0, and forgetting,
purge and consolidation (Phases 3 and 4 in [SPEC.md](SPEC.md)) are not built yet.

### Added

- Obsidian backend behind a pluggable storage port, in files, git and encrypted (Fit-compatible)
  sync modes, with a conformance suite and vault templates.
- Index, change feed and recall with authority routing: domain servers stay authoritative,
  and current recall abstains rather than guesses.
- MCP server (tools v1) with read and write tools, a write-ahead log and a single flusher that
  writes attributed changesets.
- Rules engine for every gate: secret scrubber, instruction-pattern detector, quote checks,
  scopes, quarantine and the conflict queue.
- Bearer tokens with per-token client allow lists.
- Configuration by conversation (the `onboarding` prompt), and generated account-level
  instructions for each client.
- `_inbox/` notes: written in the notes app, reviewed in the client, and ingested as
  first-party claims on approval.
- Claude Code plugin with the pv-memory skill and SessionStart and Stop hooks, and a guide
  to connecting clients read-only or read-write by scope ([docs/clients.md](docs/clients.md)).
- Container image for linux/amd64 and linux/arm64, published to `ghcr.io/happycynic/pv-memory`
  with an SBOM and build provenance.
