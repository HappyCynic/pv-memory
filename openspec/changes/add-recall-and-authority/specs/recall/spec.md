# Delta for recall

## ADDED Requirements

### Requirement: Deterministic currency
For cardinality-one predicates, THE SYSTEM SHALL treat the claim with the latest `valid_from` as current per (subject, predicate), breaking ties by `recorded_at`.

#### Scenario: Later valid_from wins
- **GIVEN** two claims for Jane `works_at`, valid from 2026-03-01 and 2026-10-14
- **WHEN** current state is resolved
- **THEN** the 2026-10-14 claim is current and the other has `valid_to` 2026-10-14
- Proof: `test_recall__deterministic_currency__later_valid_from_wins`

#### Scenario: Tie broken by recorded_at
- **GIVEN** two claims with the same `valid_from`
- **WHEN** current state is resolved
- **THEN** the later `recorded_at` wins
- Proof: `test_recall__deterministic_currency__tie_broken_by_recorded_at`

### Requirement: Validity filter
WHEN recall runs in current mode, THE SYSTEM SHALL exclude every claim whose validity window does not contain now.

#### Scenario: Superseded value excluded
- **WHEN** a client recalls Jane's employer in current mode
- **THEN** only the current claim is returned
- Proof: probe `cv-001`; `test_recall__validity_filter__superseded_value_excluded`

#### Scenario: Historical mode includes dates
- **WHEN** the same query runs in historical mode
- **THEN** both claims return with their windows
- Proof: probe `hist-001`

### Requirement: Quarantine and scope exclusion
THE SYSTEM SHALL never return quarantined items, suppressed items or items above the calling client's sensitivity scope.

#### Scenario: Muse cannot read family items
- **WHEN** a client with Muse's scope recalls a family-labelled claim
- **THEN** it is absent from results
- Proof: `test_recall__scope_exclusion__muse_cannot_read_family`

### Requirement: Abstention
WHEN no candidate clears the answer threshold, THE SYSTEM SHALL return `abstained: true` and no items.

#### Scenario: Unknown fact
- **WHEN** a client asks for a fact never stored
- **THEN** the result abstains
- Proof: probes `abs-001` to `abs-010`

### Requirement: Activation
THE SYSTEM SHALL compute base-level activation with Petrov's hybrid approximation (k = 20, lags in days floored at 0.1), and it SHALL equal the exact ACT-R sum when n ≤ k.

#### Scenario: Exact for few uses
- **WHEN** an item has 5 uses
- **THEN** the hybrid value equals the exact sum to 1e-9
- Proof: `test_recall__activation__exact_for_few_uses`

#### Scenario: Power-law decay
- **WHEN** time since last use doubles with no new uses
- **THEN** activation strictly decreases
- Proof: `test_recall__activation__power_law_decay`

### Requirement: Retrievals are not uses
THE SYSTEM SHALL journal every retrieval, but SHALL count it as a use only after `memory_feedback` or a citation in a later write.

#### Scenario: Ignored recall
- **WHEN** an item is returned but never marked used
- **THEN** its use count is unchanged
- Proof: `test_recall__retrievals_not_uses__ignored_recall`

### Requirement: Budget
THE SYSTEM SHALL keep recall output within the client's token budget (default 1,500) and report `budget_used_tokens`.

#### Scenario: Budget respected
- **WHEN** 40 claims qualify
- **THEN** the returned items fit the budget, highest activation first
- Proof: `test_recall__budget__budget_respected`

### Requirement: Context bootstrap
WHEN `memory_context` is called, THE SYSTEM SHALL return pinned items, hot claims for the topic, open handoffs, an authority summary, the pending review count and a server-minted handle.

#### Scenario: Handle returned
- **WHEN** a client calls `memory_context` with a topic
- **THEN** the result includes all six parts and a handle usable in later calls
- Proof: `test_recall__context_bootstrap__handle_returned`

### Requirement: Bootstrap budget
WHEN `memory_context` is called, THE SYSTEM SHALL return pinned items, then hot claims in activation order, only while they fit the bootstrap budget (`budget_tokens`, else `recall.bootstrap_budget_tokens`, default 200), SHALL report `budget_used_tokens` and the count left out, and SHALL apply recall's current-mode filters to both, so superseded, quarantined, suppressed and out-of-scope items never appear.

#### Scenario: Budget respected at wake-up
- **WHEN** a client calls `memory_context` without `budget_tokens` and the store holds more pinned items and hot claims than fit in 200 tokens
- **THEN** the returned pinned items and hot claims total at most 200 tokens, pinned items come before hot claims, and the result reports the number of items left out
- Proof: `test_recall__bootstrap_budget__budget_respected_at_wake_up`

#### Scenario: Filtered items excluded
- **WHEN** a client scoped to general items calls `memory_context` and the store holds a superseded pinned claim, a quarantined hot claim and a family-labelled pinned item
- **THEN** none of them is returned
- Proof: `test_recall__bootstrap_budget__filtered_items_excluded`

### Requirement: Lineage
WHEN `memory_why` is called with a claim id, THE SYSTEM SHALL return the chain from claim to evidence episodes, the user's quote, the client and the changeset (with its commit on Git backends).

#### Scenario: Chain for seeded claim
- **WHEN** a client asks why for a seeded claim
- **THEN** each link in the chain is present or explicitly marked unknown
- Proof: `test_recall__lineage__chain_for_seeded_claim`
