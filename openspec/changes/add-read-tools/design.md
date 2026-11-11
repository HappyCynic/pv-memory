# Design notes: add-read-tools

- The MCP server uses the official Python SDK v2 (`mcp.server.mcpserver.MCPServer`), Streamable HTTP, stateless JSON responses. Every tool is a thin wrapper over a core function from the previous slices; the architecture test keeps it that way.
- Write tools are registered with their full v1 schemas now and return the `phase_not_enabled` refusal, so the contract freezes complete and Phase 2 only changes behavior.
- `core/instructions.py` already exists with its tests (`test_instructions__generated_from_config__*`, `test_instructions__pins_from_memory__*`). This slice adds the resource and the over-budget CLI exit test.
- The contract snapshot test already guards additive-only evolution; the backend-neutral surface test scans schemas for path-like property names.
- Model-visible results never carry bytes or URLs. Downloads, when the Files track arrives, go in `_meta`, which models do not see.
- The Docker image binds to loopback by default; exposing it is the deployer's choice.
