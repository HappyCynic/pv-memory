---
type: system-config
config: scopes
---
# Client scopes

Each client acts within its scope. A client names itself on each call; no client and no plan is special-cased, and any client can be made read-only by setting its write mode to `none` (ADR-001). Every call also carries a bearer token from the server's own config file, outside this vault, and a call may claim only the clients its token lists (ADR-020). Adapted from kanbanr's agent scopes; scopes guard against mistakes and casual crossings, not a hostile client.

```yaml
clients:
  claude:
    write_mode: direct
    may_write: [semantic, episodic, reference, working, attachment, pin_request, skill_proposal]
    read_labels: [general, personal, family, health, finance]
    verdicts: true
  claude-code:
    write_mode: direct
    may_write: [semantic, episodic, reference, working, attachment, pin_request, skill_proposal]
    read_labels: [general, personal, family, health, finance]
    verdicts: true
  chatgpt:
    write_mode: direct
    may_write: [semantic, episodic, reference, working, attachment, pin_request, skill_proposal]
    read_labels: [general, personal, family]
    verdicts: true
  gemini:
    write_mode: direct
    may_write: [semantic, episodic, working]
    read_labels: [general, personal, family]
    verdicts: false
  muse:
    write_mode: quarantine
    may_write: [quarantine]
    read_labels: [general]
    verdicts: false
task_scopes:
  default_hours: 8
  max_hours: 72
```
