# Tasks: add-recall-and-authority

- [ ] 1. Finish `core/types.py` and the canonical record rules for all seven memory types.
- [ ] 2. Complete `core/rules.py` read-side checks: validity window, quarantine exclusion, sensitivity scope, suppression. Tests: `test_core_architecture__closed_check_vocabulary__*`, `test_core_architecture__thin_front_ends__*`.
- [ ] 3. Keep `core/activation.py`, `core/supersession.py` and `core/approvals.py` passing; extend tests to the recall scenarios.
- [ ] 4. Implement recall: hybrid candidates, one-hop entity expansion, filters, scoring, thresholds, budget, abstention, retrieval journal. Tests: `test_recall__*`.
- [ ] 5. Implement context bootstrap and lineage as core functions. Tests: `test_recall__context_bootstrap__*`, `test_recall__lineage__*`.
- [ ] 6. Implement authority-hint classification from the registry, reloaded on a config change from the change feed. Tests: `test_authority__*`.
- [ ] 7. Seed probes (current-value, historical, abstention, authority) and a probe runner; record an early reading in the change folder.
