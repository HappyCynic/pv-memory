# Design notes: add-recall-and-authority

- Everything in this slice is a core function with no MCP dependency. Scenarios that name a tool (memory_context, memory_why) are proved by calling the core function the tool will wrap; `add-read-tools` only wires them up.
- The rules engine's check vocabulary is a closed enum. Read-side checks added here: validity window, quarantine exclusion, sensitivity scope, suppression. Each returns pass, warn, block or override-recorded.
- Currency is computed, never stored by an LLM: per (subject, predicate) for cardinality-one predicates, latest `valid_from` wins, `recorded_at` breaks ties.
- Scoring combines activation with retrieval similarity; thresholds and weights come from the policies config, so calibration (Phase 4) changes config, not code.
- Retrievals are journalled but count as uses only after feedback or a later citation; the journal lives in mem-system.
- The probe runner calls core directly so probes can run in CI with fixtures and against a real store by the deployer.
- Existing tests for activation, supersession, approvals and rules already carry these capability prefixes and stay as they are.
- Embedders are modular, like storage backends: `storage/embedders/` holds one module per runtime behind `open_embedder`, and core never imports one. fastembed (ONNX on CPU, no PyTorch) is the first, as an optional extra; `none` stays a valid setting, with full-text recall only. Each adapter applies its model's query and document prefixes. The index stores the embedder's name and dimension and re-embeds on a mismatch, so vectors from two models never mix. ADR-004 then picks the default embedder and model rather than the only one. An adapter that sends text off the server host still needs the user's approval before it is added.
