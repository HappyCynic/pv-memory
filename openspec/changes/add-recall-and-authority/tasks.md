# Tasks: add-recall-and-authority

- [x] 1. Finish `core/types.py` and the canonical record rules for all seven memory types.
- [x] 2. Complete `core/rules.py` read-side checks: validity window, quarantine exclusion, sensitivity scope, suppression. Tests: `test_core_architecture__closed_check_vocabulary__*`, `test_core_architecture__thin_front_ends__*`.
- [x] 3. Keep `core/activation.py`, `core/supersession.py` and `core/approvals.py` passing; extend tests to the recall scenarios.
- [x] 4. Implement recall: hybrid candidates, one-hop entity expansion, filters, scoring, thresholds, budget, abstention, retrieval journal. Tests: `test_recall__*`.
- [x] 5. Implement context bootstrap and lineage as core functions. Tests: `test_recall__context_bootstrap__*`, `test_recall__lineage__*`.
- [x] 6. Implement authority-hint classification from the registry, reloaded on a config change from the change feed. Tests: `test_authority__*`.
- [x] 7. Seed probes (current-value, historical, abstention, authority) and a probe runner; record an early reading in the change folder. The runner reports retrieval recall@5 and answer correctness (expected value returned, or a correct abstention) separately, never one blended score, and never compares against vendor leaderboards.
- [x] 8. Enforce the bootstrap budget in context bootstrap: pinned items, then hot claims, within `budget_tokens` or `recall.bootstrap_budget_tokens`. Tests: `test_recall__bootstrap_budget__budget_respected_at_wake_up`, `test_recall__bootstrap_budget__filtered_items_excluded`.
- [ ] 9. Before ADR-004 is accepted, run the probe set with at least two local embedding models, holding everything else fixed, and record recall@5 and answer correctness for each in the change folder. A measurement task: its proof is the recorded result, not a test.
- [ ] 10. Let the probe runner compare two variants on the same probes and embedding model, and run scoped recall (entity or domain filter before vector search) against unscoped. Record the result per probe family in the change folder for the user to decide ADR-016. A measurement task: its proof is the recorded result, not a test.
