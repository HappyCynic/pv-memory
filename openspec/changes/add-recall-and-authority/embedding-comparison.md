# Embedding comparison (task 10, step b) — evidence for ADR-004

Recorded 2026-11-14. The user decides ADR-004; this file only reports.

## Setup

- Probe set: `tests/evals/household.yaml` (244 claims, 6 canaries, 228 probes), committed in 1e109c8 before any run.
- Configs: `vault-templates/mem-core` policies, scopes and authorities; run at the set's `run_at`; client `claude` unless the probe names one.
- Held fixed: seeds, configs, run time and the pipeline. Varied: embedder, and `answer_threshold` swept 0–0.90.
- Embedders: none (control), and through fastembed 0.9.1 (onnxruntime 1.32.0): `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions), `BAAI/bge-small-en-v1.5` (384), `BAAI/bge-base-en-v1.5` (768).
- Two conditions: the template's semantic forgetting threshold (τ = −1.5), and τ turned off (−99). See finding 1 for why.
- Reproduce: `uv sync --extra fastembed`, then `uv run python tests/evals/compare_models.py --embedder fastembed --model <name> [--semantic-tau=-99]`.
- Before these runs, a tokenizer bug was fixed: possessives of names ending in "s" ("Carlos's") no longer fail to match the name. All conditions below include the fix.

## Findings

1. **Decay dominates before the embedder matters.** The seeds have no usage history, so in current mode ACT-R forgets any claim not recorded recently, stable facts included (a 2015 marriage, a 2020 birthday). With the template τ, the control answers 22% of direct current-value probes; with τ off, 72%. Under the template τ, at the control's abstention, no model improves current-value correctness by more than 5 points. Real stores build usage history, but imported or rarely used facts behave like these seeds.
2. **With τ off, every model trades abstention for answers.** Higher thresholds restore abstention and lose reworded answers. No model keeps the control's abstention at its 0.6 threshold (93%) and also answers most reworded questions.
3. **At equal abstention, bge-small leads.** Holding abstention at 100% (the control's level from 0.65 up), each model's best current-value correctness: control 36%, MiniLM 42% (0.65), bge-base 39% (0.70), bge-small 62% (0.70). The near-equal rows: bge-base reaches 54% at 0.65 with 98% abstention.
4. **This contradicts the published ranking** (bge-base above bge-small). Similarity scales differ by model, so a threshold sweep partly measures calibration, not only retrieval. Step (c) checks this with independent data.
5. **Historical reworded questions stay unanswered at safe thresholds** for every model (0–6%), so the vector signal does not yet help historical recall.
6. **Leakage, canary and authority stay at 100% and the stale-answer rate at 0%** in every run, as expected: embeddings never reach the filters.

## Results, τ off

Correctness by family and tag at each threshold (percent). R@5 is recall@5 of the returned items.

| Embedder | Thr | current | historical | abstention | cv direct | cv reworded | hist reworded | near-miss | unknown | R@5 cv reworded |
|---|---|---|---|---|---|---|---|---|---|---|
| none | 0.60 | 36 | 36 | 93 | 72 | 0 | 0 | 92 | 100 | 0 |
| none | 0.65 | 36 | 36 | 100 | 72 | 0 | 0 | 100 | 100 | 0 |
| MiniLM | 0.55 | 71 | 65 | 64 | 92 | 50 | 36 | 56 | 100 | 50 |
| MiniLM | 0.60 | 54 | 49 | 84 | 82 | 25 | 8 | 81 | 100 | 25 |
| MiniLM | 0.65 | 42 | 39 | 100 | 75 | 10 | 3 | 100 | 100 | 10 |
| bge-small | 0.60 | 91 | 60 | 39 | 98 | 85 | 39 | 28 | 88 | 85 |
| bge-small | 0.65 | 78 | 51 | 75 | 98 | 57 | 19 | 69 | 100 | 57 |
| bge-small | 0.70 | 62 | 39 | 100 | 95 | 30 | 6 | 100 | 100 | 30 |
| bge-base | 0.55 | 90 | 64 | 45 | 95 | 85 | 39 | 33 | 100 | 85 |
| bge-base | 0.60 | 74 | 51 | 77 | 95 | 52 | 22 | 72 | 100 | 52 |
| bge-base | 0.65 | 54 | 39 | 98 | 88 | 20 | 3 | 97 | 100 | 20 |
| bge-base | 0.70 | 39 | 36 | 100 | 75 | 2 | 0 | 100 | 100 | 2 |

Leakage, canary and authority: 100% in every row. Stale-answer rate: 0% in every row.

## Results, template τ (−1.5)

| Embedder | Thr | current | historical | abstention | cv direct | cv reworded |
|---|---|---|---|---|---|---|
| none | 0.60 | 11 | 36 | 95 | 22 | 0 |
| MiniLM | 0.60 | 14 | 49 | 95 | 22 | 5 |
| bge-small | 0.70 | 14 | 39 | 100 | 25 | 2 |
| bge-small | 0.60 | 19 | 60 | 84 | 25 | 12 |
| bge-base | 0.60 | 16 | 51 | 95 | 25 | 8 |

## Cost (Apple M5 Pro, 15 cores, 48 GB; a small Linux host will be slower)

| Embedder | Download | Load | Embed 244 claims | Per question | Peak memory |
|---|---|---|---|---|---|
| none | — | — | 0.02 s | — | 61 MB |
| MiniLM | ~90 MB | 1.2 s | 0.33 s | 1.2 ms | 266 MB |
| bge-small | ~67 MB | 0.2 s | 0.57 s | 2.6 ms | 263 MB |
| bge-base | ~210 MB | 0.3 s | 1.29 s | 6.7 ms | 524 MB |

## Caveats

- One author wrote the data and the questions. Reworded questions come from one template per attribute, so results move in clumps (all "Which company employs X?" probes pass or fail together).
- Some probes tagged `direct` do not share the answer's key word ("What car does X drive?" against "drives a silver minivan"; "Which languages" against "speaks"). They were left as committed; they understate the control's direct score.
- At threshold 0, results are ranked by activation, where recency outweighs relevance, so its recall@5 is not a clean retrieval measure. The runner scores returned items only.
- Thresholds were tuned on these probes, so each model's best row flatters it.
- Step (c), the LongMemEval cross-check, has not run yet.

## Open questions for the user

- Whether stable, current facts should be exempt from τ forgetting in current mode, or whether imports should seed usage history (a design and policy question, not part of ADR-004).
- Whether `answer_threshold` should be set per embedder, since each model's similarity scale differs.
