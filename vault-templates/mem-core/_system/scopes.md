---
type: system-config
config: scopes
---
# Client scopes

Each client acts within its scope. A client names itself on each call; no client and no plan is special-cased, and any client can be made read-only by setting its write mode to `none` (ADR-001). Every call also carries a bearer token from the server's own config file, outside this vault, and a call may claim only the clients its token lists (ADR-020). Adapted from kanbanr's agent scopes; scopes guard against mistakes and casual crossings, not a hostile client.

`onboarding_template_rev` is shipped by the template: while the configs still match it, `memory_context` reports `onboarding: "pending"`, and the first configuration change you approve removes it.

`labels` is the deployment's list of sensitivity labels, each with a description for the user; every record's `sensitivity`, every client's `read_labels` and `default_label` (what an unlabelled record reads as) must name one of them.

```yaml
labels:
  general: "Fine for any connected assistant to see: preferences, general facts, public information."
  personal: "About you and your life, for assistants you trust with personal context."
  family: "About your family and household members."
  health: "Health, medical and wellbeing information."
  finance: "Money, accounts and financial details."
  work: "Your job, employer, colleagues and work projects."
default_label: personal
onboarding_template_rev: d0959d20591988ff
clients:
  claude:
    write_mode: direct
    built_in_memory: allowed   # ADR-002: may also use its own memory; keep_out (the default) says not to
    may_write: [semantic, episodic, reference, working, attachment, pin_request, skill_proposal, inbox_draft]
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
