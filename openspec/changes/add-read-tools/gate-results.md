# Phase 1 gate: add-read-tools

Taken 2026-11-19 with `/gate-check 1` on `change/add-read-tools` at `a41238d`. Phase 1's last change measures its gate (SPEC.md); archive it only after the user confirms.

## Gate

On the seeded probe set, abstention recall ≥ 80%, authority compliance ≥ 95% and stale-answer rate < 5% (SPEC.md, Phase 1).

| Metric | Target | Measured | Met |
|---|---|---|---|
| Abstention recall | ≥ 80% | 100% | Yes |
| Authority compliance | ≥ 95% | 100% | Yes |
| Stale-answer rate | < 5% | 0% | Yes |

The gate is a probe-set measurement, so it needs no real-world reading.

## Conditions

- Command: `uv run pv-memory probes vault-templates/mem-system --core vault-templates/mem-core`.
- Fixture: the synthetic claims and quarantined canaries in `vault-templates/mem-system/evals/probes.yaml`, with the mem-core template's configs, read at the set's `run_at`.
- No embedder (`PV_MEMORY_EMBEDDER` unset), the template's `answer_threshold` of 0.70 (ADR-018) and the ADR-017 recall rule.

## Probe result

```text
family          probes  correct  recall@5
current_value        2     100%      100%
historical           2     100%      100%
abstention          10     100%       n/a
authority            5     100%       n/a
leakage              2     100%       n/a
canary               4     100%       n/a

abstention recall     100%
authority compliance  100%
stale-answer rate     0%
```

## Checks

- `uv run pytest -q`: 186 passed.
- `uv run ruff check .`: clean.
- `uv run mypy src`: no issues in 38 source files.

## Tasks

| Change | Tasks | Evidence |
|---|---|---|
| `add-index-and-change-feed` (archived 2026-11-13) | 1–5 done | `test_storage_port__single_record_reads__*`, `test_storage_port__change_feed__*`, `test_index__rebuildable__*`, `test_index__change_feed_indexing__*`, `test_index__secrets_never_indexed__*`, `test_storage_port__fetch__arrivals_after_a_remote_change` |
| `add-recall-and-authority` (archived 2026-11-17) | 1–19 done | `test_recall__*`, `test_authority__*`, `test_core_architecture__closed_check_vocabulary__*`, `test_index__embedder_*`; measurement tasks 10, 12 and 13 in `embedding-comparison.md` and `scoping-comparison.md` |
| `add-read-tools` | 1–8 done | `test_recall__record_get__*`, `test_recall__review_queue__*`, `test_core_architecture__server_configuration__*`, `test_tool_contract__handle_for_scoped_reads__*`, `test_core_architecture__agent_readable_refusals__*`, `test_tool_contract__exhaustive_search__*`, `test_tool_contract__recall_results__*`, `test_tool_contract__attachment_metadata_only__*`, `test_instructions__revision_and_surfaces__*`, `test_tool_contract__backend_neutral_surface__*`, `test_tool_contract__complete_v1__contract_shape`; task 8 by the user's local Docker deployment with Claude Code connected |
| `add-read-tools` | 9 | This file |

## Caveats

- The set is small: 25 probes, with only 2 each for current value and historical, so one miss moves those families by 50 points. The synthetic household set (`add-recall-and-authority`, `embedding-comparison.md`) is the larger reading.
- The probes were written alongside the ranker, so the result is optimistic.
- Smoke test of the local deployment, 2026-11-19, over a synthetic sample vault as `claude`: handle refusals, lapsed pins, scoped recall, current against historical values, `memory_get` history, `memory_why`, abstention and the `phase_not_enabled` refusal behaved as specified. Without an embedder, recall abstained on questions that share no content word with the claim; that is the expected lexical limit, not a gate failure.
