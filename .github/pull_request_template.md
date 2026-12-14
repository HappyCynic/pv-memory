## What and why

<!-- One change per pull request. Link the issue, and the OpenSpec change if there is one. -->

## Checklist

- [ ] Tests added or updated; `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src` and `openspec validate --all --strict` pass
- [ ] Behavior changes go through an OpenSpec change, and each new scenario names its proof
- [ ] Invariants in `CLAUDE.md` hold: core decides and front ends act, core stays backend-neutral, every gate goes through `core/rules.py`, tools v1 only gains optional fields
- [ ] Nothing deployment-specific or private (hostnames, URLs, tokens, keys, real personal data); fixtures are synthetic
- [ ] `CHANGELOG.md` updated (`Unreleased`) if users will notice the change
- [ ] New files carry the SPDX header
