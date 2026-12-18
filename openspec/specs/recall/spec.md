# recall Specification

## Purpose
Recall answers a question from memory with dated, attributed evidence: hybrid candidates through the read gate, ranked by activation, within a token budget, with an explicit abstention when nothing clears the answer threshold. It also covers the context bootstrap, lineage, exhaustive search and which approved records may be returned.

## Requirements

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
THE SYSTEM SHALL never return quarantined items, suppressed items or items whose sensitivity label is not in the calling client's read labels. An item with no label reads as the deployment's default label; an item whose label the deployment does not define is an unusable record and is never read.

#### Scenario: Muse cannot read family items
- **WHEN** a client with Muse's scope recalls a family-labelled claim
- **THEN** it is absent from results
- Proof: `test_recall__scope_exclusion__muse_cannot_read_family`

#### Scenario: Undefined label unreadable
- **GIVEN** a claim labelled `legal`, a label the deployment does not define, and a client whose read labels include every defined label
- **WHEN** the client recalls it, searches for it or gets it by id
- **THEN** it is absent from recall and search, and `memory_get` answers as for a missing record
- Proof: `test_recall__quarantine_and_scope_exclusion__undefined_label_unreadable`

#### Scenario: Unlabelled item uses the default
- **GIVEN** a deployment whose default label is `family` and an unlabelled claim
- **WHEN** a client that reads `family` but not `personal` recalls it
- **THEN** it is returned
- Proof: `test_recall__quarantine_and_scope_exclusion__unlabelled_item_uses_the_default`

### Requirement: Abstention
WHEN no candidate clears the answer threshold, THE SYSTEM SHALL return `abstained: true` and no items. WHEN candidates clear the threshold but none fits the budget, THE SYSTEM SHALL NOT abstain: it returns no items, counts them in `left_out` and returns the overflow hint.

#### Scenario: Unknown fact
- **WHEN** a client asks for a fact never stored
- **THEN** the result abstains
- Proof: probes `abs-001` to `abs-010`

#### Scenario: Left out is not abstained
- **WHEN** the only match is larger than the budget, and then a client asks for a fact never stored
- **THEN** the first result returns no items, does not abstain, counts one item left out and hints at memory_search, which returns the item; the second abstains with nothing left out and no hint
- Proof: `test_recall__abstention__left_out_is_not_abstained`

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
THE SYSTEM SHALL fill the client's token budget (default 1,500) in activation order, with protected claims first, skipping any item too large for what is left and continuing with the next, and SHALL report `budget_used_tokens` and `left_out`. WHEN any item is left out, THE SYSTEM SHALL return an overflow hint telling the agent to narrow the question or use exhaustive search.

#### Scenario: Budget respected
- **WHEN** 40 claims qualify
- **THEN** the returned items fit the budget, highest activation first
- Proof: `test_recall__budget__budget_respected`

#### Scenario: Overflow hinted
- **WHEN** more items qualify than fit the budget
- **THEN** the result reports how many were left out and carries an overflow hint naming both remedies
- **AND WHEN** everything fits, no overflow hint is returned
- Proof: `test_recall__budget__overflow_hinted`

#### Scenario: Oversized item skipped
- **WHEN** a protected claim larger than the budget matches, along with three small claims
- **THEN** the three small claims are returned, the large one is counted as left out with an overflow hint, and the result does not abstain
- Proof: `test_recall__budget__oversized_item_skipped`

### Requirement: Volume-based forgetting
WHEN recall runs in current mode, THE SYSTEM SHALL NOT exclude a current, in-window semantic or procedural record because its activation is below its type's τ, and SHALL exclude episodic records below their type's τ.

#### Scenario: Cold fact returned
- **GIVEN** a current semantic claim with no uses in years, whose activation is below the semantic τ
- **WHEN** a client recalls it with a matching query in current mode
- **THEN** it is returned
- Proof: `test_recall__volume_based_forgetting__cold_fact_returned`

#### Scenario: Cold procedure returned
- **GIVEN** a procedural record whose activation is below the procedural τ
- **WHEN** a client recalls it with a matching query in current mode
- **THEN** it is returned
- Proof: `test_recall__volume_based_forgetting__cold_procedure_returned`

#### Scenario: Cold episode excluded
- **GIVEN** an episode whose activation is below the episodic τ
- **WHEN** a client recalls it with a matching query in current mode
- **THEN** it is not returned, and historical mode still returns it
- Proof: `test_recall__volume_based_forgetting__cold_episode_excluded`

### Requirement: Protected classes
THE SYSTEM SHALL place claims whose predicate is in the policies list `recall.stable_predicates`, and claims marked `core: true`, in the budget before all other items.

#### Scenario: Kept on overflow
- **GIVEN** a cold claim with a stable predicate, a cold claim marked core, and enough hotter matching claims to overflow the budget
- **WHEN** a client recalls in current mode
- **THEN** both protected claims are returned and hotter unprotected claims are the ones left out
- Proof: `test_recall__protected_classes__kept_on_overflow`

### Requirement: Exhaustive search
WHEN exhaustive search is called, THE SYSTEM SHALL return every current, in-window match that clears the answer threshold, ordered by activation, with no token budget, no candidate limit and no τ filter, and SHALL still apply the validity, quarantine, scope and suppression filters.

#### Scenario: Finds what recall left out
- **GIVEN** a query whose matches overflow the recall budget
- **WHEN** exhaustive search runs the same query
- **THEN** it returns every match, including those recall left out
- Proof: `test_recall__exhaustive_search__finds_left_out`

#### Scenario: Filters still apply
- **GIVEN** a superseded, a quarantined and an out-of-scope claim that match the query
- **WHEN** exhaustive search runs in current mode
- **THEN** none of them is returned
- Proof: `test_recall__exhaustive_search__filters_still_apply`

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

### Requirement: Approved procedures only
WHEN recall considers a procedural record, THE SYSTEM SHALL return it only while its status is approved and its `approved_rev` matches the hash of its current content, checked in the read gate as `approval_current`, so proposed, retired and edited skills are never recalled; reverting a skill to the approved text SHALL restore its approval.

#### Scenario: Approved skill recalled
- **WHEN** a vault holds an approved skill whose `approved_rev` matches its content, and a question matches its description
- **THEN** recall returns it, keyed by its `name`
- Proof: `test_recall__approved_procedures__approved_skill_recalled`

#### Scenario: Proposed skill withheld
- **WHEN** the same skill is proposed, and then retired
- **THEN** it is indexed, but recall abstains both times
- Proof: `test_recall__approved_procedures__proposed_skill_withheld`

#### Scenario: Edited skill withheld
- **WHEN** an approved skill's body is edited after approval, and then reverted to the approved text
- **THEN** recall abstains after the edit and returns the skill again after the revert
- Proof: `test_recall__approved_procedures__edited_skill_withheld`

### Requirement: Lapsed pins flagged
WHEN a pinned item's `approved_rev` no longer matches its content, THE SYSTEM SHALL still return it in context bootstrap and recall, with `approval: lapsed` on the item, until the user can re-approve it (memory_verdict, Phase 2); a pin whose approval matches SHALL carry no approval field.

#### Scenario: Lapsed pin flagged
- **WHEN** a pin the user approved is edited in the vault
- **THEN** context bootstrap and recall both return it with the edited text and `approval: lapsed`, where before the edit it carried no approval field
- Proof: `test_recall__pinned_approvals__lapsed_pin_flagged`

### Requirement: Record get
WHEN a client asks for one record by id, THE SYSTEM SHALL return it only if it passes the read gate in historical mode, with its evidence, its history and its lineage on request, and SHALL answer an unknown or withheld id with the same not-found result, so the answer never reveals that a withheld record exists.

#### Scenario: Superseded claim with history
- **WHEN** a client gets a claim that a newer claim superseded, including its history
- **THEN** the result holds the claim with its validity window and, under history, both versions of that subject and predicate, oldest first
- Proof: `test_recall__record_get__superseded_claim_with_history`

#### Scenario: Withheld record not found
- **WHEN** a client gets a quarantined item, a claim outside its read labels, and an id that does not exist
- **THEN** all three return the same not-found result
- Proof: `test_recall__record_get__withheld_record_not_found`

### Requirement: Review queue
WHEN a client asks for pending items, THE SYSTEM SHALL return up to the limit of pending items within the client's read labels, filtered by the requested kinds: conflicts first, then quarantine items soonest to expire, inferences held for ratification, pin requests, configuration proposals, records marked wrong or contradicted, and proposed skills by name, each with its kind, statement, content revision and the verdicts it allows, which are none when the client's scope does not allow verdicts.

#### Scenario: Pending items listed
- **WHEN** a store holds a pending quarantine item, a reviewed one and a proposed skill, and a client that may record verdicts asks for up to ten items
- **THEN** it gets the pending item and the proposal, each with its revision and allowed verdicts, and not the reviewed item
- Proof: `test_recall__review_queue__pending_items_listed`

#### Scenario: Verdicts follow scope
- **WHEN** a client whose scope does not allow verdicts asks for pending items
- **THEN** each item lists no allowed verdicts
- Proof: `test_recall__review_queue__verdicts_follow_scope`

#### Scenario: Write-path items listed
- **WHEN** the log holds a conflict, a held inference and a pin request
- **THEN** the review lists the conflict first, then the inference with verdict `ratify`, then the pin request, each with its revision
- Proof: `test_recall__review_queue__write_path_items_listed`

#### Scenario: Configuration proposals after pin requests
- **WHEN** the queue holds a pin request, a configuration proposal and a proposed skill
- **THEN** the review lists the pin request, then the configuration proposal with kind `config_change`, then the skill
- Proof: `test_recall__review_queue__configuration_proposals_after_pin_requests`

### Requirement: Inbox notes in the review queue
WHEN a client asks for pending items, THE SYSTEM SHALL list inbox notes not yet ingested as kind `inbox`, after configuration proposals and before records marked wrong or contradicted and proposed skills, within the same read-label and verdict rules as every other kind.

#### Scenario: Inbox notes after configuration proposals
- **WHEN** the queue holds a configuration proposal, a pending inbox note and a proposed skill
- **THEN** the review lists the configuration proposal, then the inbox note with kind `inbox` and verdicts `approve`, `reject` and `skip`, then the skill
- Proof: `test_recall__inbox_notes_in_the_review_queue__inbox_notes_after_configuration_proposals`

#### Scenario: Counted in pending review
- **WHEN** a client calls `memory_context` while one inbox note it may read is pending
- **THEN** `pending_review` counts that note
- Proof: `test_recall__inbox_notes_in_the_review_queue__counted_in_pending_review`

### Requirement: Inbox review lists recorded claims
WHEN the review queue returns an inbox item, THE SYSTEM SHALL include the note's `drafted_by`, `about` and `source_kind` when present, and the claims citing the note so far, each with its id, statement and a status of `held`, `live`, `rejected` or `no_longer_in_note`; THE SYSTEM SHALL NOT list a held claim citing a pending inbox note as a separate `override` item.

#### Scenario: Claims listed under their note
- **GIVEN** a drafted note with one held claim and one claim whose line the user has since deleted
- **WHEN** a client asks for inbox items
- **THEN** the note lists both claims, one `held` and one `no_longer_in_note`, and neither appears as an `override` item
- Proof: `test_recall__inbox_review_lists_recorded_claims__claims_listed_under_their_note`

### Requirement: Lineage names the inbox note
WHEN `memory_why` is called for a claim whose evidence names an inbox note, THE SYSTEM SHALL return the note's id, `about`, `drafted_by` and whether it is ingested; WHEN the claim carries `note_quote`, THE SYSTEM SHALL return it as `note_quote` and SHALL mark `user_quote` unknown with the reason that a client drafted the words.

#### Scenario: Drafted claim's lineage
- **GIVEN** an approved drafted claim
- **WHEN** a client asks why
- **THEN** the evidence names the note with its `drafted_by`, `note_quote` holds the quoted line, and `user_quote` is marked unknown naming the drafting client
- Proof: `test_recall__lineage_names_the_inbox_note__drafted_claims_lineage`

### Requirement: References on get only
WHEN `memory_get` is called with `include: ["references"]`, THE SYSTEM SHALL return each Reference the record cites with its id, domain, authority, label, external id and status, or only its id and `found: false` when it is missing or outside the client's read labels; THE SYSTEM SHALL NOT return a Reference's `external_id` from `memory_recall`, `memory_search` or `memory_context`.

#### Scenario: Get includes references
- **WHEN** a client gets a claim citing a calendar reference, including references
- **THEN** the result lists the Reference with its domain, authority, label, external id and status
- Proof: `test_recall__references_on_get_only__get_includes_references`

#### Scenario: Recall never returns the external id
- **WHEN** a client recalls the claim, and recalls words in the Reference's label
- **THEN** the claim's item lists the Reference id, the Reference's item shows its label, and no item holds the external id
- Proof: `test_recall__references_on_get_only__recall_never_returns_the_external_id`

#### Scenario: Unreadable reference withheld
- **WHEN** a claim cites a Reference outside the client's read labels
- **THEN** `memory_get` with references returns only that Reference's id and `found: false`
- Proof: `test_recall__references_on_get_only__unreadable_reference_withheld`

### Requirement: Reference labels in review
WHEN an inbox note cites references, THE SYSTEM SHALL list each in the note's review item with its id, domain and label, or with its id and `found: false` when it is missing or outside the client's read labels, and SHALL NOT include its external id.

#### Scenario: Drafted note lists what it cites
- **WHEN** a note drafted with one calendar reference is listed by `memory_review`
- **THEN** the item's `references` holds that reference's id, domain and label, and no external id
- Proof: `test_recall__reference_labels_in_review__drafted_note_lists_what_it_cites`

### Requirement: Reference table in responses
WHEN recall, search or context returns items that cite references, THE SYSTEM SHALL return one `references` map from each cited id to its domain and label, each id once, with `found: false` and no label for a reference that is missing or outside the client's read labels, SHALL count the map against the token budget where there is one, and SHALL NOT include any external id.

#### Scenario: Each reference listed once
- **WHEN** recall returns three claims recorded from one meeting note
- **THEN** the response's `references` holds the meeting's reference once, with its domain and label, and each claim keeps the id
- Proof: `test_recall__reference_table_in_responses__each_reference_listed_once`

#### Scenario: External id never returned
- **WHEN** recall, search and context return claims that cite a reference
- **THEN** none of the responses holds its external id
- Proof: `test_recall__reference_table_in_responses__external_id_never_returned`

#### Scenario: Unreadable reference has no label
- **WHEN** a returned claim cites a reference outside the client's read labels
- **THEN** its entry is `found: false` with no domain or label
- Proof: `test_recall__reference_table_in_responses__unreadable_reference_has_no_label`

#### Scenario: Table counts against the budget
- **WHEN** recall's budget fits a claim but not the claim and its reference's entry
- **THEN** the claim is left out and counted in `left_out`
- Proof: `test_recall__reference_table_in_responses__table_counts_against_the_budget`

### Requirement: Currency across aliases
THE SYSTEM SHALL resolve currency for one-value predicates per entity, treating a claim whose subject is an alias of an entity as that entity's, and SHALL NOT return a claim marked `merged_into` from current-mode recall.

#### Scenario: Alias-written claim supersedes
- **GIVEN** an entity `john-doe` with alias `jon-doe`, and one-value claims under both subjects
- **WHEN** a client recalls the predicate in current mode
- **THEN** only the latest claim of the two is returned
- Proof: `test_recall__currency_across_aliases__alias_written_claim_supersedes`

### Requirement: Alias review items
WHEN an alias proposal is pending and within the client's read labels, `memory_review` SHALL list it with kind `alias`, its id and revision, a question naming both entities, the claims under the proposed alias, and the verdicts `approve`, `reject` and `skip`.

#### Scenario: Alias proposal in review
- **WHEN** a near-miss filed a proposal and a client that may record verdicts calls `memory_review` with `kinds: ["alias"]`
- **THEN** the item asks whether `jon-doe` is the same as `john-doe` and lists the claim that raised it
- Proof: `test_recall__alias_review_items__alias_proposal_in_review`
