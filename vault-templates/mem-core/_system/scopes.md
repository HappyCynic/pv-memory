---
type: system-config
config: scopes
---
# Client scopes

Each client acts within its scope. A client names itself on each call; no client and no plan is special-cased, and any client can be made read-only by setting its write mode to `none` (ADR-001). To bind a client to a credential, add `credential_ref` to its scope: it names a server secret (an environment variable, or a file named by the same name plus `_FILE`), never the credential itself, and calls claiming that client must then present it as a bearer token (ADR-006). Adapted from kanbanr's agent scopes; scopes guard against mistakes and casual crossings, not a hostile client.

```yaml
clients:
  # Example of a credential-bound client:
  #   claude:
  #     credential_ref: PV_MEMORY_TOKEN_CLAUDE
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
