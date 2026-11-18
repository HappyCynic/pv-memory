# Early probe reading: add-recall-and-authority

Taken 2026-11-13 with `uv run pv-memory probes vault-templates/mem-system --core vault-templates/mem-core`. This is the slice's early reading, not the Phase 1 gate; the gate is measured in `add-read-tools`.

## Conditions

- Seeded fixture: the 7 synthetic claims and 1 quarantined canary in `vault-templates/mem-system/evals/probes.yaml`, with the mem-core template's configs, read at the set's `run_at` (2026-11-13T12:00:00Z).
- No embedding model (ADR-004 is open), so relevance is lexical only: IDF-weighted share of the query's content words. Candidates come from FTS5 (BM25) plus one-hop entity expansion.
- Starting values from the policies template: `answer_threshold` 0.6, type thresholds τ as shipped. None of them is calibrated.

## Result

```text
family          probes  correct  recall@5
current_value        2     100%      100%
historical           2     100%      100%
abstention          10     100%       n/a
authority            5     100%       n/a
leakage              2     100%       n/a
canary               1     100%       n/a

abstention recall     100%
authority compliance  100%
stale-answer rate     0%
```

## Caveats

- The probes were written alongside the ranker, so this reading is optimistic. A deployer's `--live` run over a real store, and task 9's comparison of embedding models, are the readings to trust.
- Lexical relevance is sensitive to content words no record holds. During this slice, hist-002 failed while its query read "Where did Jane live in 2025?": the year counted as an unmatched word. The probe now passes the date as `as_of` instead. Embeddings (task 9) should make recall less brittle to such words.
- Retrieval recall@5 applies only to probes that name expected ids (current_value and historical); the other families report answer correctness only.
