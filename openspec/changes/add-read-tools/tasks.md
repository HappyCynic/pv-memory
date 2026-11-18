# Tasks: add-read-tools

- [ ] 1. Implement the six read tools (`memory_context`, `memory_recall`, `memory_search`, `memory_get`, `memory_why`, `memory_review`) in `adapters/mcp_server.py` as thin calls into core; write tools return the `phase_not_enabled` refusal. Test: `test_core_architecture__agent_readable_refusals__*`.
- [ ] 2. Add `memory_search` to `schemas/tools.v1.json` as the thirteenth tool, over `recall.search`, with the description from design.md; extend the `memory_recall` and `memory_context` descriptions for `overflow_hint` and `approval: lapsed`; update the design doc's tool table and tool count. Tests: `test_tool_contract__exhaustive_search__*`, `test_tool_contract__recall_results__*`.
- [ ] 3. Return attachment metadata from `memory_get` without bytes or URLs. Test: `test_tool_contract__attachment_metadata_only__*`.
- [ ] 4. Serve generated instructions from the `memory://instructions/{client}` resource, sharing `core/instructions.py` with the CLI. Tests: `test_instructions__revision_and_surfaces__*`.
- [ ] 5. With the user's confirmation, freeze `schemas/tools.v1.json`; keep the snapshot test and add the backend-neutral surface test. Tests: `test_tool_contract__*`.
- [ ] 6. Build the Docker image and connect Claude (user step: the deployment, its gateway and the connector live in the deployment's own repo).
- [ ] 7. Run the gate and record results in the change folder.
