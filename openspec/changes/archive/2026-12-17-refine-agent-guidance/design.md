# Design: refine-agent-guidance

## #29: per-operation relabel ids
`check` keeps `relabels` (target → ids), which `_relabel_ops` applies, and adds `relabel_ids`: one list per relabel operation, in order. `statement` reads the nth relabel's own list. The stored proposal keeps `relabels` as before, so proposals filed by v0.4.0 still apply.

## #31: supersede statement
`supersede(..., statement=None)`: when a statement is given, it is the new claim's statement; otherwise the current replace and fallback run. The statement passes the write gate inside `remember`, so the secret scrubber, instruction patterns and schema all apply. The contract gains `statement` (string, minLength 1) with a description asking for one sentence in the user's terms.

## #40: suggestions
`config_key_problem` keeps its messages and appends a hint:
- **The first part is not a configuration,** but a later part is: drop the parts before it and retry.
- **A configuration's child is unknown,** and that configuration's object has exactly one property whose schema is a free-form map (`additionalProperties` is an object, or `patternProperties` is set): insert that property.
- **A suggestion is offered only when it passes `config_key_problem` itself.**
- **Otherwise:** the configuration's example key, from `EXAMPLE_KEYS = {scopes: scopes/clients/<client>/read_labels, authorities: authorities/domains/<domain>/master, policies: policies/recall/budget_tokens}`.

The onboarding guide's line of examples lists one operation per configuration.

## #41: instruction by case
`identity.resolve` builds the refusal's instruction from `names`:
- **One name:** "This connection's client name is {name}. Call again with client {name}."
- **Several names:** "Ask the user which of these names this client is ({names}), then use that one. Do not guess."
- **No token:** unchanged.

## #57: wording
- **Every step is shortened.** Steps 5 and 6 (episodes and feedback) become one step.
- **The authority line** becomes "Masters: calendar, contacts → pim-server; pantry → pantry-server. Follow authority_hints; never answer those from memory."
- **The onboarding step** keeps its client name, which the prompt needs.
- **The bound:** the test renders the worst case and asserts `len(text) + len(pin block for one 100-character pin) <= 1500`.
