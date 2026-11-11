# Open decisions

Each decision blocks the phase listed. Record the choice here (status, date, rationale), then update the design doc if it changes the design.

| ID | Decision | Options | Blocks | Status |
| --- | --- | --- | --- | --- |
| ADR-001 | ChatGPT write access | Read-only plan with the inbox bridge; Business workspace for writes | Phase 2 | Proposed |
| ADR-002 | Built-in client memory | Off in every client; kept for style preferences only | Phase 2 | Proposed |
| ADR-003 | Consolidation and extraction model | Local on the server host; API model for quality | Phase 4; Files track | Proposed |
| ADR-004 | Embedding model | Local; API | Phase 1 | Proposed |
| ADR-005 | Mobile Git client (Obsidian backend) | A dedicated Git app such as Working Copy; Obsidian Git plugin | Phase 0 | Proposed |
| ADR-006 | Low-trust client tier (e.g. Muse) | Separate credential on the same server; separate server instance | Phase 2 | Proposed |
| ADR-007 | Hard purge and sensitive store | Monthly or on demand; encrypt a sensitive store or not | Phase 3 | Proposed |
| ADR-008 | Work store | None; a separate store under an employer-approved account | Any | Proposed |
| ADR-009 | Transcript archive | Run the 60-day trial; skip; choose capture sources | Optional track | Proposed |
| ADR-010 | Next storage backend | Logseq; Notion; Anytype; AppFlowy; Joplin; OneNote (as mirror). Decide after a spike per candidate | Backends track | Proposed |
| ADR-011 | Residency defaults | Which sensitivity labels each cloud, self-hosted or best-effort backend and the blob store may hold | Backends track; Files track | Proposed |
| ADR-012 | Mirror edits | Strictly read-only mirrors; mirror edits feed the inbox as captures | Backends track | Proposed |
| ADR-013 | Files in the tool contract | Optional `x-mcp-file` attachment fields on existing write tools; a new file tool in a later contract version. Wait for a stable revision of the MCP file-uploads extension | Files track | Proposed |
| ADR-014 | Blob store | Server data volume; S3-compatible object store; backend-native file storage. Also: may small files be copied into the vault for offline viewing | Files track | Proposed |

## Template

```markdown
### ADR-00X: <title>
- Status: Accepted | Rejected | Superseded
- Date:
- Decision:
- Rationale:
- Consequences:
```
