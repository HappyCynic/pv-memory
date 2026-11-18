# Embedding comparison (task 10, steps b and c) — evidence for ADR-004

Recorded 2026-11-14 (household set) and 2026-11-16 (LongMemEval). The user decides ADR-004; this file only reports.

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

## Cross-check on LongMemEval (step c)

LongMemEval (Wu et al. 2024, MIT licence), the `longmemeval_s_cleaned` split: 500 questions, each with its own haystack of about 50 chat sessions (19,195 unique sessions in all). The data was downloaded locally and is not committed; only the summaries in `longmemeval-runs/` are.

- Adapter: `tests/evals/longmemeval.py`. Each session becomes one semantic record and goes through the real indexing path; a fresh index per question holds only that question's haystack. The scrubber refused 44 sessions as secrets (every run alike), which left 470 answerable questions with evidence. 30 questions are `_abs` (no answer exists).
- Held fixed: template configs, τ off (−99), the token budget lifted so it never decides what is returned. Varied: embedder, and `answer_threshold` swept 0–0.80.
- Answer correctness needs a judge model and is not scored. Two measures instead: **retrieval** (sessions ranked by one signal alone; recall@5 any/all, comparable in kind to the paper's) and **pipeline** (pv-memory's recall: evidence in the returned top 5, the share of answerable questions answered, and abstention on `_abs`).
- Reproduce: `uv run python tests/evals/longmemeval.py --data <dir>/longmemeval_s_cleaned.json --embedder fastembed --model <name>`.

### Retrieval (470 questions)

| Signal | recall_any@5 | recall_all@5 |
|---|---|---|
| Full text alone | 97.4 | 86.0 |
| MiniLM vectors alone | 92.3 | 77.7 |
| bge-small vectors alone | 92.1 | 79.8 |
| bge-base vectors alone | 95.1 | 84.5 |

### Pipeline (percent)

| Embedder | Thr | evidence in top 5 | answered | abstention (`_abs`) |
|---|---|---|---|---|
| none | 0.50 | 83.2 | 88.1 | 46.7 |
| none | 0.60 | 70.0 | 73.4 | 53.3 |
| none | 0.65 | 63.2 | 66.8 | 60.0 |
| MiniLM | 0.50 | 85.5 | 89.8 | 46.7 |
| MiniLM | 0.60 | 73.4 | 77.0 | 53.3 |
| MiniLM | 0.65 | 65.1 | 68.7 | 60.0 |
| bge-small | 0.55 | 89.8 | 96.4 | 30.0 |
| bge-small | 0.60 | 86.2 | 90.0 | 50.0 |
| bge-small | 0.65 | 78.1 | 81.5 | 56.7 |
| bge-base | 0.55 | 86.0 | 90.2 | 50.0 |
| bge-base | 0.60 | 79.1 | 82.6 | 53.3 |
| bge-base | 0.65 | 71.3 | 74.9 | 60.0 |

At 0.80 every embedder abstains on 70% of `_abs` questions and none higher; the rest stay answered because their words match a session (the question is about something partly discussed).

Evidence in top 5 by question type at 0.60:

| Embedder | knowledge-update | multi-session | single-session-assistant | single-session-preference | single-session-user | temporal-reasoning |
|---|---|---|---|---|---|---|
| none | 90.3 | 72.7 | 55.4 | 26.7 | 87.5 | 63.8 |
| MiniLM | 90.3 | 73.6 | 76.8 | 36.7 | 87.5 | 63.8 |
| bge-small | 95.8 | 90.9 | 96.4 | 66.7 | 90.6 | 74.0 |
| bge-base | 91.7 | 78.5 | 98.2 | 50.0 | 87.5 | 66.9 |

Embedding the 19,195 sessions took 133 s (MiniLM), 747 s (bge-small) and 2,247 s (bge-base) on the machine in the Cost section.

### Step (c) findings

7. **The ranking depends on what is measured.** On vectors alone, bge-base leads (95.1 / 84.5), as published, and bge-small and MiniLM tie. Through the pipeline at equal abstention, bge-small and bge-base tie: 86.2% at 50% abstention for bge-small (0.60) and 86.0% for bge-base (0.55); and at 53–57% abstention, 78–79% for both. That supports finding 4: the household gap between the bge models is mostly threshold calibration, not retrieval quality.
8. **Every embedder beats the control at equal abstention.** At 53.3% abstention: control 70.0%, MiniLM 73.4%, bge-base 79.1%; bge-small has no row at exactly 53.3% and falls between 86.2% (50.0%) and 78.1% (56.7%). The largest gains are on questions about what the assistant said (55% to 96–98%) and on preferences (27% to 50–67%), where the question shares few words with the session.
9. **Full-text retrieval alone beats every vector model here**, unlike on the household set. LongMemEval questions usually reuse the session's words, and each session is long: the models read only its first 512 tokens (256 for MiniLM), so a vector stands for the start of a session. pv-memory's records are single facts, well under that limit, so this matters for episodes and long notes, not claims.
10. **Abstention on LongMemEval stays low for every embedder** (at most 70% at 0.80, against 100% on the household set). Its `_abs` questions are built to be near-misses of real sessions, and relevance in pv-memory takes the larger of the lexical and vector signals, so lexical overlap alone carries them over the threshold.
11. **Cost differs more than quality.** bge-base took three times bge-small's embedding time here and twice its memory on the household set (524 MB against 263 MB) for no pipeline gain.

## Threshold sweep under the ADR-017 rule (task 12, 2026-11-17)

Run after task 11, with the template's policies as shipped: semantic and procedural records are no longer dropped below τ, stable predicates fill the budget first. Embedders: none and `BAAI/bge-small-en-v1.5` (the ADR-004 default). Summaries are in `threshold-runs/`. Reproduce with `compare_models.py` (no `--semantic-tau`) and `longmemeval.py`, as above.

### Household set (percent)

| Thr | none: current | none: abstention | bge-small: current | bge-small: abstention | bge-small: cv reworded | bge-small: historical | bge-small: near-miss |
|---|---|---|---|---|---|---|---|
| 0.50 | 29 | 68 | 42 | 7 | 42 | 49 | 0 |
| 0.55 | 35 | 82 | 64 | 14 | 65 | 56 | 0 |
| 0.60 | 36 | 93 | 89 | 39 | 82 | 57 | 28 |
| 0.65 | 36 | 100 | 78 | 75 | 57 | 51 | 69 |
| 0.70 | 36 | 100 | 62 | 100 | 30 | 39 | 100 |
| 0.75 | 36 | 100 | 40 | 100 | 0 | 36 | 100 |
| 0.80 | 36 | 100 | 36 | 100 | 0 | 36 | 100 |

Leakage, canary and authority stay at 100% and the stale-answer rate at 0% in every row. Without an embedder, nothing changes from 0.65 up.

### LongMemEval (percent)

| Thr | none: evidence in top 5 | none: abstention | bge-small: evidence in top 5 | bge-small: abstention |
|---|---|---|---|---|
| 0.55 | 76.6 | 50.0 | 89.8 | 30.0 |
| 0.60 | 70.0 | 53.3 | 86.2 | 50.0 |
| 0.65 | 63.2 | 60.0 | 78.1 | 56.7 |
| 0.70 | 55.3 | 63.3 | 66.0 | 63.3 |
| 0.75 | 48.1 | 66.7 | 56.6 | 66.7 |

### Task 12 findings

12. **The rule reproduces the τ-off results.** The household rows match the τ-off runs above within 2 points (bge-small at 0.60: 89% current here, 91% there); LongMemEval is identical, since its adapter already set τ off and its records use no stable predicate.
13. **The trade-off for one threshold.** With bge-small on, 0.60 answers the most (89% current) but declines only 39% of trick questions; 0.65 declines 75% and answers 78%; 0.70 declines all of them and answers 62%. Without an embedder, any value from 0.65 up declines all of them and answers 36%. On LongMemEval, abstention rises slowly with the threshold for both (50–67%), because its trick questions share words with real sessions.
14. **A shared threshold lands on both.** At 0.70, both configurations decline every household trick question; at 0.60, the no-embedder deployment keeps 93% but bge-small falls to 39%.
15. **Oversized items abstain under a real budget.** LongMemEval sessions run to thousands of tokens, so the adapter lifts the budget. Under the template's 1,500 tokens, a top-ranked item larger than the budget leaves the result empty, which reads as an abstention. Claims are far smaller, so this does not affect the household set; it matters for long episodes and notes. Resolved 2026-11-17 (task 19): the result already carried `left_out` and an overflow hint pointing at memory_search, but also said it abstained, and the fill stopped at the first misfit. Now an oversized item is skipped and the fill continues, and matches left out for size never count as an abstention.

The user chose 0.70 (ADR-018, 2026-11-17); the template and the code default now use it. On the seeded gate set at 0.70, abstention recall is 100% without an embedder and 90% with bge-small, which answers abs-010 ("Who is Jane's manager at Acme Corp?") with Jane's employer; every other family stays at 100%.

## Decisions taken on this evidence (2026-11-17)

- ADR-004: local models, opt-in, `BAAI/bge-small-en-v1.5` the default model.
- ADR-017: τ no longer filters current recall of semantic claims; the budget forgets by volume, with protected classes and an exhaustive search tool.
- ADR-018: one answer threshold for every embedder, set to 0.70 after the task 12 rerun.
- ADR-016: recall stays unscoped; entity scoping showed no gain at 0.70 (task 13, `scoping-comparison.md`).
