# Design notes: add-recall-and-authority

- Everything in this slice is a core function with no MCP dependency. Scenarios that name a tool (memory_context, memory_why) are proved by calling the core function the tool will wrap; `add-read-tools` only wires them up.
- The rules engine's check vocabulary is a closed enum. Read-side checks added here: validity window, quarantine exclusion, sensitivity scope, suppression. Each returns pass, warn, block or override-recorded.
- Currency is computed, never stored by an LLM: per (subject, predicate) for cardinality-one predicates, latest `valid_from` wins, `recorded_at` breaks ties.
- Scoring combines activation with retrieval similarity; thresholds and weights come from the policies config, so calibration (Phase 4) changes config, not code.
- Retrievals are journalled but count as uses only after feedback or a later citation; the journal lives in mem-system.
- The probe runner calls core directly so probes can run in CI with fixtures and against a real store by the deployer.
- Existing tests for activation, supersession, approvals and rules already carry these capability prefixes and stay as they are.
