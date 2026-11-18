---
type: system-config
config: policies
pv_memory_schema: 1
---
# Memory policies

Starting values from the design. They are guesses to tune, not findings: the monthly calibration job proposes changes for approval.

```yaml
types:
  working:    {decay_d: null, tau: null, ttl_hours: 72}
  episodic:   {decay_d: 0.5, tau: -2.0}
  semantic:   {decay_d: 0.4, decay_d_volatile: 0.6, tau: -1.5}
  procedural: {decay_d: 0.2, tau: -2.5}
  pinned:     {decay_d: null, tau: null}
  quarantine: {decay_d: null, tau: null, ttl_days: 14}
  reference:  {decay_d: null, tau: null}
retention_classes:
  ephemeral: 30
  standard: 365
  evidence: while-cited
  legal-hold: never
recall:
  budget_tokens: 1500
  bootstrap_budget_tokens: 200
  answer_threshold: 0.7           # least relevance (0-1) to answer; below it recall abstains
  candidate_limit: 100
  stable_predicates: [birthday, married_to, partner_of, parent_of, child_of, sibling_of, name]  # kept first on overflow
  beta_rel: 1.0
  beta_range: 0.3
  tau_range_days: 30
  beta_sal: 0.5
  s_max: 0.8
  beta_trust: 2.0
  lag_floor_days: 0.1
  hybrid_k: 20
  hot_margin: 1.0
  dormant_after_days: 180
committer:
  interval_minutes: 5
  max_ops: 20
files:
  uploads_enabled: false          # MCP file-uploads extension; off until ADR-013
  max_inline_bytes: 1048576
  max_size: 26214400
  accept: [image/png, image/jpeg, application/pdf, text/plain, text/markdown]
  extraction: true
  blob_labels: [general, personal, family]
```
