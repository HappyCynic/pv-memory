# Tasks: add-read-tools

- [ ] 1. Implement the five read tools in `adapters/mcp_server.py` as thin calls into core; write tools return the `phase_not_enabled` refusal. Test: `test_core_architecture__agent_readable_refusals__*`.
- [ ] 2. Return attachment metadata from `memory_get` without bytes or URLs. Test: `test_tool_contract__attachment_metadata_only__*`.
- [ ] 3. Serve generated instructions from the `memory://instructions/{client}` resource, sharing `core/instructions.py` with the CLI. Tests: `test_instructions__revision_and_surfaces__*`.
- [ ] 4. With the user's confirmation, freeze `schemas/tools.v1.json`; keep the snapshot test and add the backend-neutral surface test. Tests: `test_tool_contract__*`.
- [ ] 5. Build the Docker image and connect Claude (user step: the deployment, its gateway and the connector live in the deployment's own repo).
- [ ] 6. Run the gate and record results in the change folder.
