# Change: add-recall-and-authority (Phase 1, slice 2 of 3)

## Why

Reads must be trustworthy before anything writes: currency, validity filtering, abstention and authority hints decide whether clients can rely on memory at all. Design sections: Typed memory model; Read path; Authority registry; pv-memory MCP server (rules engine).

## What Changes

- pv-memory-core: record types, the rules engine with its closed check vocabulary, ACT-R activation (Petrov hybrid), the deterministic currency resolver, content-hash approvals
- Recall over the index: hybrid candidates, one-hop entity expansion, validity, quarantine and scope filters, scoring, thresholds, budget and abstention
- Context bootstrap and lineage as core functions (the tools that call them arrive in `add-read-tools`)
- Authority hints from the authorities config, reloaded when the change feed reports a config change
- Modular embedders behind `open_embedder`, like the storage backends: fastembed first as an optional extra, `none` by default, and a re-embed when the model changes
- A seeded probe set in `mem-system/evals/probes.yaml` and a probe runner that calls core directly
- Volume-based forgetting (ADR-017): τ no longer filters current recall of semantic or procedural records, only episodic ones; the budget forgets by activation, protected claims (stable predicates in policies, or claims marked core) fill it first, an overflow hint says what to do when items were left out, and an exhaustive search core function returns every current match (`add-read-tools` wires it as a tool)

## Capabilities

### New Capabilities

- `core-architecture`: thin front ends and the closed check vocabulary
- `recall`: currency, validity and scope filtering, abstention, activation, budget, context bootstrap and lineage
- `authority`: authority hints and registry reload

### Modified Capabilities

- `index`: embedder selection and embedder consistency

## Dependencies

- `add-index-and-change-feed` archived first

## Impact

- Code: `core/types.py`, `core/rules.py`, `core/activation.py`, `core/supersession.py`, `core/approvals.py`, new recall and authority modules in `core/`, `storage/embedders/`, the `fastembed` extra in `pyproject.toml`, `vault-templates/mem-system/evals/`, `schemas/records.schema.json` (optional `core`), `schemas/config.schema.json` (`recall.stable_predicates`), the template policies, and the design doc's read path

## Gate

Contributes to the Phase 1 gate in SPEC.md. The probe runner reports abstention recall, authority compliance and stale-answer rate at the end of this slice, as an early reading; the gate itself is measured in `add-read-tools`.
