# Scoped against unscoped recall (task 13, 2026-11-17)

Evidence for ADR-016. Measured on the synthetic household set (`tests/evals/household.yaml`, 228 probes) and the seeded gate set (`vault-templates/mem-system/evals/probes.yaml`, 25 probes), with the template configs, at the chosen answer threshold of 0.70 (ADR-018), with no embedder and with `BAAI/bge-small-en-v1.5` (ADR-004). Raw output is in `scoping-runs/`; the runner is `tests/evals/compare_scoping.py`.

## Method

Recall is unchanged. The runner wraps the index so that full-text and vector search return only records about the entities the question names. Filters, scoring, the threshold and the budget then run as designed. Everything else is held fixed: the seeds, the configs, the embedding model and the run time.

- **unscoped:** recall as designed (ADR-016 option b).
- **scoped:** candidates are records whose subject the question names (option a). A question naming no known subject falls back to unscoped.
- **scoped-strict:** as scoped, but a question naming no known subject gets no candidates, so recall abstains.

A subject is named when one of its slug's name tokens is a word of the question. For example, `hana-sato` is named by "Hana". When several subjects match, those matching the most tokens are kept. No model call decides the scope.

The household set's records carry no `domain`, so domain scoping is not measured. The set also has no questions that name a person only by relationship, such as "my wife", so the cost of a missed scope is measured only on unknown names.

## Results (percent: correct / recall@5)

### Household set at 0.70, no embedder

| Family | Probes | Unscoped | Scoped | Scoped-strict |
| --- | --- | --- | --- | --- |
| current_value | 80 | 36 / 36 | 36 / 36 | 36 / 36 |
| historical | 72 | 36 / 36 | 36 / 36 | 36 / 36 |
| abstention | 44 | 100 | 100 | 100 |
| leakage | 16 | 100 | 100 | 100 |
| authority | 10 | 100 | 100 | 100 |
| canary | 6 | 100 | 100 | 100 |

No probe changes outcome.

### Household set at 0.70, bge-small

| Family | Probes | Unscoped | Scoped | Scoped-strict |
| --- | --- | --- | --- | --- |
| current_value | 80 | 62 / 62 | 62 / 62 | 62 / 62 |
| historical | 72 | 39 / 39 | 39 / 39 | 39 / 39 |
| abstention | 44 | 100 | 100 | 100 |
| leakage | 16 | 100 | 100 | 100 |
| authority | 10 | 100 | 100 | 100 |
| canary | 6 | 100 | 100 | 100 |

No probe changes outcome. Reworded questions stay at 30% (current value) and 6% (historical) in all three variants.

### Seeded gate set at 0.70, bge-small

Every family is identical across the variants. abs-010 ("Who is Jane's manager at Acme Corp?") is scoped to `jane-doe` and is still answered with Jane's employer in all three.

### Below the chosen threshold, bge-small (for context)

| Family | 0.60 unscoped | 0.60 scoped | 0.60 strict | 0.0 unscoped | 0.0 scoped | 0.0 strict |
| --- | --- | --- | --- | --- | --- | --- |
| current_value | 89 | 90 | 90 | 15 | 56 | 56 |
| historical | 57 | 57 | 57 | 25 | 53 | 53 |
| abstention | 39 | 39 | 41 | 0 | 0 | 18 |
| leakage, authority, canary | 100 | 100 | 100 | 100 | 100 | 100 |

At 0.60, scoping changes two probes:

- h-cv-073 ("Which languages does Omar speak?") is fixed by both scoped variants.
- h-abs-037 ("Who is Nadia Volkov married to?", an unknown name) abstains only under strict scoping.

## Findings

16. **At 0.70, scoping changes nothing.** Every family scores the same under all three variants, with and without an embedder, on both probe sets. That makes scoping non-inferior in every family, which is ADR-016's adoption bar, but it shows no gain.

    The reason is that scoping only removes other people's records from the candidates, and at 0.70 none of them clear the threshold anyway. That is why near-miss abstention is already 100%.

17. **Scoping does not fix same-entity near misses.** abs-010 is about Jane, and the claim that wrongly answers it is also about Jane. Scoping by entity cannot separate them; only the threshold or the relevance score can.

18. **Scoping matters when the threshold lets more through.**
    - At 0.60 it fixes one current-value probe.
    - With the threshold at 0, it lifts recall@5 from 15% to 56% (current value) and from 25% to 53% (historical).

    At threshold 0, other people's records with higher activation crowd the top five, because activation ranks with relevance as only one term. Scoping hides that ranking weakness rather than fixing it; it would matter again if the threshold were lowered.

19. **Strict scoping is the only variant that abstains on unknown names without help from the threshold.** It does that for all 8 unknown-entity probes at threshold 0, against none unscoped, and for h-abs-037, the one unknown-entity probe unscoped recall answers at 0.60.

    The cost isn't measured here: a question that names a known person only by relationship or nickname would get no candidates at all.

20. **Cost.** Scoping adds a name match per question. As measured, it also runs full-text and vector search over every record before cutting to the scope; a real implementation would filter inside the search instead. No latency was measured.

The user rejected scoping for now (ADR-016, 2026-11-17): recall stays unscoped, as designed.
