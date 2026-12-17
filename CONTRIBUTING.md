# Contributing to pv-memory

Thanks for helping. Bug reports, fixes and focused features are welcome; for anything larger
than a small fix, open an issue first so we can agree on the approach.

**Security issues:** do not open a public issue. Report them privately through GitHub's
private vulnerability reporting (the repository's **Security** tab); see
[SECURITY.md](SECURITY.md).

Everyone taking part is expected to follow the [code of conduct](CODE_OF_CONDUCT.md).

## Where things are decided

- [`docs/design/pv-memory-design.md`](docs/design/pv-memory-design.md) is the design of
  record. Read the section you are touching first.
- [`openspec/specs/`](openspec/specs/) holds current behavior as EARS requirements, and
  [`openspec/changes/`](openspec/changes/) holds work in flight, one change per slice.
- [`SPEC.md`](SPEC.md) is the phase runbook: what is built, what comes next, and each
  phase's gate.
- [`docs/decisions/README.md`](docs/decisions/README.md) lists the decisions (ADRs), open
  and accepted. Open ones are decided by the maintainer; propose options in an issue.
- [`CLAUDE.md`](CLAUDE.md) is the working agreement for coding agents, and its invariants
  apply to everyone.

## Development setup

You need Python 3.14 and [uv](https://docs.astral.sh/uv/), plus Node for the OpenSpec CLI.
Or open the repository in its dev container (`.devcontainer/`), which has all of them,
Docker and Claude Code.

```sh
uv sync
npm install -g @fission-ai/openspec@1.17.0
```

## Checks

CI runs these on every pull request; run them before you push:

```sh
uv run pytest -q
uv run ruff check .
uv run mypy src
openspec validate --all --strict
```

The tests need no network and no real vault: they use synthetic stores built from
`vault-templates/` and fixtures such as "Jane Doe" and "Acme Corp".

## How a change is made

Behavior changes go through OpenSpec:

1. Propose a change (`/opsx:propose` in Claude Code, or by hand in `openspec/changes/`):
   proposal, delta specs, design and tasks. Each requirement is EARS-style, and each scenario
   names its proof, a test called `test_<capability>__<requirement>__<scenario>` or a probe id.
2. Implement it task by task. A task is done when its named tests pass and ruff and mypy are
   clean.
3. Archive it once merged, which folds its delta specs into `openspec/specs/`.

Small fixes that do not change specified behavior need no OpenSpec change.

## Ground rules

The invariants in [`CLAUDE.md`](CLAUDE.md) are the rules. The ones contributions most often
meet:

- **Core decides, front ends act.** Only `core` and `storage` read or write stores or build
  records; `tests/test_architecture.py` enforces it.
- **Core is backend-neutral.** Native formats live in a backend's codec, never in core.
- **One rules engine.** A new gate is a new check in `core/rules.py`'s closed vocabulary.
- **The contract is versioned.** Within tools v1, only optional fields are added.
- **Nothing deployment-specific or private.** No hostnames, server URLs, tokens, keys or real
  personal data in code, tests, docs or issues. Use synthetic fixtures.
- **Dependencies** must have permissive licences compatible with Apache-2.0 (MIT, BSD,
  Apache, PSF, MPL-2.0 unmodified). No GPL/LGPL. A dependency that sends vault content off
  the host needs a design discussion first.
- **Credit ideas.** When you adopt an idea from another project, add a row to
  [`docs/lineage.md`](docs/lineage.md).
- New Python files start with the SPDX header:

  ```python
  # SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
  # SPDX-License-Identifier: Apache-2.0
  ```

## Pull requests

- Keep each pull request to one change, with tests.
- Add a line to the `Unreleased` section of [`CHANGELOG.md`](CHANGELOG.md) for anything a
  user would notice.
- Commits to `main` must be signed (SSH or GPG signing both work).
- By contributing you agree that your contribution is licensed under the
  [Apache License 2.0](LICENSE), as described in its section 5.
