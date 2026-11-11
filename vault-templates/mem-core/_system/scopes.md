---
type: system-config
config: scopes
---
# Client scopes

Each client acts within a scope tied to its own credential. `credential_ref` names a secret on the server, never the credential itself. Adapted from kanbanr's agent scopes; scopes guard against mistakes and casual crossings, not a hostile client.

```yaml
clients:
  claude:
    credential_ref: PV_MEMORY_TOKEN_CLAUDE
    write_mode: direct
    may_write: [semantic, episodic, reference, working, attachment, pin_request, skill_proposal]
    read_labels: [general, personal, family, health, finance]
    verdicts: true
  claude-code:
    credential_ref: PV_MEMORY_TOKEN_CLAUDE_CODE
    write_mode: direct
    may_write: [semantic, episodic, reference, working, attachment, pin_request, skill_proposal]
    read_labels: [general, personal, family, health, finance]
    verdicts: true
  chatgpt:
    credential_ref: PV_MEMORY_TOKEN_CHATGPT
    write_mode: direct          # set to none on a read-only plan (ADR-001)
    may_write: [semantic, episodic, reference, working, attachment, pin_request, skill_proposal]
    read_labels: [general, personal, family]
    verdicts: true
  gemini:
    credential_ref: PV_MEMORY_TOKEN_GEMINI
    write_mode: direct
    may_write: [semantic, episodic, working]
    read_labels: [general, personal, family]
    verdicts: false
  muse:
    credential_ref: PV_MEMORY_TOKEN_MUSE
    write_mode: quarantine
    may_write: [quarantine]
    read_labels: [general]
    verdicts: false
task_scopes:
  default_hours: 8
  max_hours: 72
```
