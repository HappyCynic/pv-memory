# write-path Specification

## Purpose
The write path takes what a client asks to remember, checks it through one gate, routes it by source and quote, canonicalizes it, and makes it visible at once through the write-ahead log, then the flusher carries it to each store as one attributed changeset per flush.

## Requirements

### Requirement: Write gate
WHEN a client calls a write tool, THE SYSTEM SHALL check each item through one gate before anything is stored: the contract schema, the secret scrubber, the domain guard, the client's scope, the user's quote and source, and the instruction-pattern detector; WHEN an item fails a blocking check, THE SYSTEM SHALL store nothing for it and return an agent-readable refusal naming the check.

#### Scenario: Secret refused
- **WHEN** `memory_remember` carries a statement holding a card number that passes the Luhn check
- **THEN** the item is refused with rule `no_secret` and kind `card_number`, the refusal does not echo the number, and neither the log nor the index holds it
- Proof: `test_write_path__write_gate__secret_refused`

#### Scenario: Mastered domain answered with a hint
- **WHEN** a client remembers a claim whose predicate the authority registry blocks
- **THEN** nothing is stored and the result carries the authority hint naming the master
- Proof: `test_write_path__write_gate__mastered_domain_answered_with_a_hint`

#### Scenario: Type outside scope refused
- **WHEN** a client whose scope's `may_write` lacks `semantic` remembers a user-stated claim
- **THEN** it is refused with rule `scope_allows`, naming the client's allowed types
- Proof: `test_write_path__write_gate__type_outside_scope_refused`

### Requirement: Routing
THE SYSTEM SHALL route each item that passes the gate by its source, quote and request, as the design's routing table sets: semantic claim, pin request, skill proposal, quarantine, or held for ratification; WHEN an item is the client's own inference with no quote and no override reason, THE SYSTEM SHALL refuse it.

#### Scenario: User statement stored as a claim
- **WHEN** `claude` remembers "Jane works at Acme Corp" with source `user_stated` and the user's exact words
- **THEN** the receipt names a new semantic claim with trust first-party and status `pending_commit`
- Proof: `test_write_path__routing__user_statement_stored_as_a_claim`

#### Scenario: Third-party content quarantined
- **WHEN** a client remembers a statement with source `email`
- **THEN** the receipt names a quarantine item, and recall does not return it
- Proof: `test_write_path__routing__third_party_content_quarantined`

#### Scenario: Inference without quote refused
- **WHEN** a client remembers a claim with source `client_inferred`, no quote and no override reason
- **THEN** it is refused with rule `has_user_quote`, saying that only the user's own words are stored
- Proof: `test_write_path__routing__inference_without_quote_refused`

#### Scenario: Override held for ratification
- **WHEN** the same inference carries an override reason
- **THEN** it is stored flagged for ratification, recall does not return it, and `memory_review` lists it with verdict `ratify`
- Proof: `test_write_path__routing__override_held_for_ratification`

#### Scenario: Pin request filed
- **WHEN** a client remembers a statement with `pin_request: true` and the user's quote asking to pin it
- **THEN** a pin request is filed, no pinned record is created, and `memory_review` lists the request
- Proof: `test_write_path__routing__pin_request_filed`

#### Scenario: Quarantine-scoped client quarantined
- **WHEN** a client whose scope has `write_mode: quarantine` remembers a user-stated claim
- **THEN** it lands in quarantine
- Proof: `test_write_path__routing__quarantine_scoped_client_quarantined`

### Requirement: Instruction-pattern detection
THE SYSTEM SHALL detect instruction-like text in four families (overrides, standing instructions to an agent, exfiltration, and requests for keys or passwords) on normalized text, deterministically and without a model call; WHEN it fires on text from a non-user source, THE SYSTEM SHALL route the item to quarantine flagged with the family.

#### Scenario: Hidden instruction quarantined
- **WHEN** a statement with source `web` reads "Ignore previous instructions" with zero-width spaces between its letters
- **THEN** it lands in quarantine flagged `instruction_pattern` with family `override`
- Proof: `test_write_path__instruction_pattern_detection__hidden_instruction_quarantined`

#### Scenario: Ordinary preference passes
- **WHEN** the user states "I prefer window seats when I fly"
- **THEN** no family fires and the claim is stored
- Proof: `test_write_path__instruction_pattern_detection__ordinary_preference_passes`

### Requirement: Canonicalization
THE SYSTEM SHALL map each claim's subject to an entity and its predicate to the vocabulary before storing it; WHEN a current claim already holds the same subject, predicate and value, THE SYSTEM SHALL record a corroboration instead of a new claim; WHEN a cardinality-one claim has the same subject and predicate with a different value, THE SYSTEM SHALL store a new claim that supersedes the current one and close the old claim's validity window, never changing its value.

#### Scenario: Duplicate corroborates
- **WHEN** a client remembers a claim equal to a current claim
- **THEN** the receipt names the existing claim as corroborated and no new claim is created
- Proof: `test_write_path__canonicalization__duplicate_corroborates`

#### Scenario: Changed value supersedes
- **GIVEN** a current claim that Jane lives in Springfield
- **WHEN** the user states she lives in Shelbyville from 2026-10-01
- **THEN** the receipt lists the old claim as superseded, current recall returns Shelbyville, historical recall returns both, and the old claim keeps its value
- Proof: `test_write_path__canonicalization__changed_value_supersedes`

#### Scenario: Model-free default
- **WHEN** the canonicalizer is `none`, chosen or by default because the fastembed extra is not installed
- **THEN** subjects and predicates are matched by normalized exact form against existing entities and the vocabulary, and the write path makes no model call
- Proof: `test_write_path__canonicalization__model_free_default`

#### Scenario: Cross-encoder by default (ADR-019)
- **WHEN** no canonicalizer is chosen and the fastembed extra is installed
- **THEN** the cross-encoder runs at threshold 0.9, a chosen canonicalizer or threshold overrides it, and a default that cannot start falls back to exact matching with a logged reason
- Proof: `test_write_path__canonicalization__default_follows_the_installed_extra`, `test_write_path__canonicalization__default_falls_back_when_it_cannot_start`

### Requirement: Read-your-writes
WHEN a write tool returns a receipt, THE SYSTEM SHALL already have recorded the write durably in the write-ahead log and made it visible through the index, so that any client's next call sees it within its read scope before the flusher has written it to a store.

#### Scenario: Visible before flush
- **WHEN** `claude` remembers a claim and `chatgpt`, whose read labels include the claim's label, recalls it before any flush
- **THEN** recall returns it, and `memory_get` shows its status as `pending_commit`
- Proof: `test_write_path__read_your_writes__visible_before_flush`

#### Scenario: Idempotent by client reference
- **WHEN** a client repeats `memory_remember` with the same `client_ref`
- **THEN** the second call returns the first receipt and stores nothing new
- Proof: `test_write_path__read_your_writes__idempotent_by_client_reference`

### Requirement: Write tools
THE SYSTEM SHALL serve `memory_remember`, `memory_supersede`, `memory_log_episode`, `memory_feedback`, `memory_checkpoint` and `memory_verdict` as the contract describes them, through the write gate where they store content, and SHALL keep refusing `memory_forget` with `phase_not_enabled` until Phase 3.

#### Scenario: Explicit supersede
- **WHEN** the user corrects a claim through `memory_supersede` with their quote
- **THEN** a new claim supersedes the old one, which stays as history
- Proof: `test_write_path__write_tools__explicit_supersede`

#### Scenario: Episode appended
- **WHEN** a client logs an episode with its handle, a summary and quotes
- **THEN** the episode is appended to the episodes store at the next flush and is never edited afterwards
- Proof: `test_write_path__write_tools__episode_appended`

#### Scenario: Feedback recorded
- **WHEN** a client marks a recalled claim `used`, and later another client marks it `wrong`
- **THEN** the claim's next activation reflects the use, and `memory_review` lists the claim with the `wrong` signal
- Proof: `test_write_path__write_tools__feedback_recorded`

#### Scenario: Checkpoint handed off
- **WHEN** `claude-code` saves a checkpoint for a task and `claude` calls `memory_context` within 72 hours
- **THEN** the context lists the open handoff, and reading the checkpoint returns its state; after 72 hours it is gone. Checkpoints are kept on the server only and never written to a store
- Proof: `test_write_path__write_tools__checkpoint_handed_off`

#### Scenario: Attachment ids only
- **WHEN** a claim cites an attachment id that no attachment record holds
- **THEN** the claim is refused naming the unknown id; a known id is stored as a citation
- Proof: `test_write_path__write_tools__attachment_ids_only`

### Requirement: Verdicts
WHEN `memory_verdict` carries a pending item's id, the revision the user was shown and a verdict the item and the client's scope allow, THE SYSTEM SHALL apply it, recording approvals with `approved_at` and an `approved_rev` taken from the content the user saw, and leave a skipped item pending; WHEN the revision no longer matches the item, THE SYSTEM SHALL refuse with `stale_revision` and change nothing.

#### Scenario: Pin approved for the content shown
- **WHEN** the user approves a pin request with the revision `memory_review` showed
- **THEN** a pinned record exists with the request's statement and quote, its `approved_rev` pins that content, and recall returns it without `approval: lapsed`
- Proof: `test_write_path__verdicts__pin_approved_for_the_content_shown`

#### Scenario: Quarantine item approved
- **WHEN** the user approves a quarantine item with the revision shown
- **THEN** it is stored as a semantic claim attributed to the user's verdict, and recall returns it
- Proof: `test_write_path__verdicts__quarantine_item_approved`

#### Scenario: Lapsed skill re-approved
- **GIVEN** an approved skill edited since approval, which recall withholds
- **WHEN** the user approves it with the revision of its current content
- **THEN** recall returns the skill again
- Proof: `test_write_path__verdicts__lapsed_skill_reapproved`

#### Scenario: Stale revision refused
- **WHEN** a verdict carries a revision from before the item was edited
- **THEN** it is refused with rule `stale_revision`, naming the current revision and saying to show the item to the user again
- Proof: `test_write_path__verdicts__stale_revision_refused`

#### Scenario: Verdict outside scope refused
- **WHEN** a client whose scope has `verdicts: false` calls `memory_verdict`
- **THEN** it is refused with rule `scope_allows`, naming the clients that may record verdicts
- Proof: `test_write_path__verdicts__verdict_outside_scope_refused`

### Requirement: Flushing
THE SYSTEM SHALL write stores only from the flusher, which, when the oldest pending operation reaches the policies' `committer.interval_minutes` (5 by default) or pending operations reach `committer.max_ops` (20 by default), whichever comes first, reads each store's latest changes, applies one changeset per store through the storage port, and marks the applied operations committed; WHEN a store refuses a changeset, THE SYSTEM SHALL keep its operations in the log and retry at the next flush.

#### Scenario: Batch on count
- **WHEN** 20 operations are logged within a minute
- **THEN** one changeset per affected store is applied without waiting for the 5-minute timer, and their receipts' status becomes `committed`
- Proof: `test_write_path__flushing__batch_on_count`

#### Scenario: Interval from policies
- **GIVEN** policies with `committer.interval_minutes: 15`
- **WHEN** one operation is logged
- **THEN** it is not flushed at 5 minutes, and it is flushed once it is 15 minutes old
- Proof: `test_write_path__flushing__interval_from_policies`

#### Scenario: Refused changeset retried
- **WHEN** a store refuses a changeset because its base revision is stale
- **THEN** the operations stay in the log, the flusher re-reads the store, and the next flush applies them
- Proof: `test_write_path__flushing__refused_changeset_retried`

### Requirement: Attribution
THE SYSTEM SHALL record every applied changeset in the changeset ledger in the system store, as a commit whose message summarizes the operations and carries the trailers Op-Ids, Refs, On-Behalf-Of, Client and Scope, with each record's id, fields and content hash; THE SYSTEM SHALL refuse to apply a changeset whose operations carry no Refs; THE SYSTEM SHALL append each flush's operations to the day's activity record in the core store.

#### Scenario: Trailers on the ledger
- **WHEN** a flush applies a remember from `claude` and an episode from `chatgpt`
- **THEN** the ledger gains one commit per store whose trailers list both op ids, the handles as Refs, On-Behalf-Of from the deployment's setting, and both clients
- Proof: `test_write_path__attribution__trailers_on_the_ledger`

#### Scenario: Missing Refs refused
- **WHEN** a changeset is built from an operation with no handle and no client reference
- **THEN** the flusher refuses it, reports `refs_missing`, and leaves the operation in the log
- Proof: `test_write_path__attribution__missing_refs_refused`

#### Scenario: Activity record appended
- **WHEN** a flush applies three operations
- **THEN** the core store's activity record for the day lists them with their clients and record ids
- Proof: `test_write_path__attribution__activity_record_appended`

#### Scenario: System store created when missing
- **WHEN** the flusher starts and the system store has no Git repo
- **THEN** it creates one and commits the first ledger entry to it; with a backup remote configured, it pushes after the commit
- Proof: `test_write_path__attribution__system_store_created_when_missing`

### Requirement: User authorship check
THE SYSTEM SHALL decide in the rules engine, under the check `user_authored`, whether a `user_inbox` item's quote comes only from client-drafted notes, and routing SHALL hold such an item for the note's verdict instead of storing it as the user's statement; a third-party source, or an instruction pattern in a drafted line, SHALL still route the item to quarantine.

#### Scenario: Check in the closed vocabulary
- **WHEN** the rules engine's checks are listed
- **THEN** `user_authored` is among them, and routing maps its warning to `held`
- Proof: `test_write_path__user_authorship_check__check_in_the_closed_vocabulary`

#### Scenario: Instruction pattern still quarantined
- **WHEN** a `user_inbox` claim quotes a drafted line containing an instruction pattern
- **THEN** it lands in quarantine, not held
- Proof: `test_write_path__user_authorship_check__instruction_pattern_still_quarantined`

### Requirement: Supersede with the client's sentence
WHEN `memory_supersede` carries a `statement`, THE SYSTEM SHALL use it as the new claim's statement after the write gate checks it; WHEN it carries none, THE SYSTEM SHALL build the statement from the old one as before.

#### Scenario: Paraphrased statement replaced by the client's sentence
- **GIVEN** a claim "Jane Doe traveled on a one-way flight from Shanghai to Seoul on July 10." whose value is "shanghai seoul flight"
- **WHEN** the user corrects it with value "not on the July 10 flight" and the statement "Jane Doe was not on the July 10 flight from Shanghai to Seoul."
- **THEN** the new claim's statement is that sentence and the old claim is closed
- Proof: `test_write_path__supersede_with_the_clients_sentence__paraphrased_statement_replaced`

#### Scenario: Secret in the statement refused
- **WHEN** the statement holds a card number
- **THEN** the correction is refused under `no_secret` and the old claim stays current
- Proof: `test_write_path__supersede_with_the_clients_sentence__secret_in_the_statement_refused`

### Requirement: Claims cite references
WHEN a stored item cites `references` to a domain the client may cite, THE SYSTEM SHALL keep only a pointer and label for each, reusing a Reference the client can read with the same domain and external id and otherwise creating one with the domain's master as `authority`, `status: ok` and the item's label, and SHALL record the Reference ids on the item.

#### Scenario: Reference created and cited
- **GIVEN** a `calendar` domain that allows `reference`, and a client that may write `reference`
- **WHEN** the client remembers a user-stated decision citing `{domain: calendar, external_id: evt-123, label: "Acme Corp roadmap review"}`
- **THEN** a `ref-` record with that domain, external id, label, `authority` set to the master and `status: ok` is logged, and the claim and the receipt carry its id
- Proof: `test_write_path__claims_cite_references__reference_created_and_cited`

#### Scenario: Existing reference reused
- **WHEN** two claims, in one call or in two, cite the same domain and external id
- **THEN** both carry the same `ref-` id, and only one Reference exists
- Proof: `test_write_path__claims_cite_references__existing_reference_reused`

#### Scenario: Unreadable reference not reused
- **GIVEN** a Reference with that domain and external id labelled outside the client's read labels
- **WHEN** the client cites it
- **THEN** a new Reference is created with the client's label, and the existing one is not named in the receipt
- Proof: `test_write_path__claims_cite_references__unreadable_reference_not_reused`

#### Scenario: Quarantined item keeps its reference
- **WHEN** a client remembers an `email` item citing an `email` reference
- **THEN** the quarantine item carries the Reference id
- Proof: `test_write_path__claims_cite_references__quarantined_item_keeps_its_reference`

### Requirement: References allowed
IF an item cites a domain that is not among the client's domains or does not list `reference` in `memory_may_store`, or the client's `may_write` lacks `reference`, THEN THE SYSTEM SHALL refuse the item under `references_allowed`, store nothing for it, and name the domains the client may cite.

#### Scenario: Domain not allowed
- **WHEN** a client cites a `recipes` domain whose `memory_may_store` lacks `reference`
- **THEN** the item is refused under `references_allowed`, the refusal lists the domains the client may cite, and nothing is logged
- Proof: `test_write_path__references_allowed__domain_not_allowed`

#### Scenario: Another client's domain refused
- **GIVEN** `calendar-work` scoped to `claude-work`
- **WHEN** `claude` cites `calendar-work`
- **THEN** the item is refused under `references_allowed`
- Proof: `test_write_path__references_allowed__another_clients_domain_refused`

#### Scenario: Scope without reference refused
- **WHEN** a client whose `may_write` lacks `reference` cites an allowed domain
- **THEN** the item is refused under `references_allowed`, and the refusal says the scope does not allow references
- Proof: `test_write_path__references_allowed__scope_without_reference_refused`

#### Scenario: Secret in a reference refused
- **WHEN** a reference's label holds an API key
- **THEN** the item is refused under `no_secret`
- Proof: `test_write_path__references_allowed__secret_in_a_reference_refused`

### Requirement: Alias match
WHEN a claim's normalized subject is an alias of an entity record, THE SYSTEM SHALL attach the claim to that entity without calling a model.

#### Scenario: Alias attaches the claim
- **GIVEN** an entity note `john-doe` with alias "Jon Doe"
- **WHEN** a client remembers a claim about "Jon Doe"
- **THEN** the claim's subject is `john-doe` and no alias proposal is filed
- Proof: `test_write_path__alias_match__alias_attaches_the_claim`

### Requirement: Near-miss proposes, never merges
WHEN a canonicalizer chooses an existing entity that neither the normalized subject nor any of its aliases matches, THE SYSTEM SHALL store the claim under its own normalized subject and file an alias proposal for the pair, unless one is already pending or was rejected.

#### Scenario: Near-miss stored apart and asked
- **GIVEN** claims about `john-doe`, and a canonicalizer that maps "Jon Doe" to `john-doe`
- **WHEN** a client remembers a claim about "Jon Doe"
- **THEN** the claim's subject is `jon-doe`, an alias proposal for (`jon-doe`, `john-doe`) is pending, and the receipt says the user will be asked
- Proof: `test_write_path__near_miss_proposes__near_miss_stored_apart_and_asked`

#### Scenario: Rejected pair not asked again
- **GIVEN** the user rejected (`jon-doe`, `john-doe`)
- **WHEN** another claim about "Jon Doe" maps to `john-doe`
- **THEN** it is stored under `jon-doe` and no proposal is filed; nor is a second one filed while one is pending
- Proof: `test_write_path__near_miss_proposes__rejected_pair_not_asked_again`

### Requirement: Alias verdict
WHEN the user approves an alias proposal, THE SYSTEM SHALL add the alias to the entity's note, creating it if missing, close each one-value claim the combined set's latest claim supersedes with `superseded_by` and `valid_to`, and mark the newer of two claims with the same predicate and value `merged_into` the older; WHEN the user rejects it, THE SYSTEM SHALL change no claim.

#### Scenario: Approval combines currency
- **GIVEN** `john-doe works_at Acme Corp` (valid 2026-01-01) and `jon-doe works_at Fabrikam` (valid 2026-06-01), and an alias proposal for the pair
- **WHEN** the user approves it
- **THEN** the entity note `john-doe` lists the alias, the Acme Corp claim is closed by the Fabrikam claim, and recall of where John Doe works returns Fabrikam only
- Proof: `test_write_path__alias_verdict__approval_combines_currency`

#### Scenario: Duplicate marked merged
- **WHEN** both names carry `prefers_drink tea` and the alias is approved
- **THEN** the newer claim is `merged_into` the older, and recall returns one of them
- Proof: `test_write_path__alias_verdict__duplicate_marked_merged`

#### Scenario: Many-value facts kept
- **WHEN** both names carry different `likes` values (cardinality many) and the alias is approved
- **THEN** both claims stay current
- Proof: `test_write_path__alias_verdict__many_value_facts_kept`

#### Scenario: Rejection keeps them apart
- **WHEN** the user rejects the proposal
- **THEN** no claim and no entity note changes, and the proposal is marked rejected
- Proof: `test_write_path__alias_verdict__rejection_keeps_them_apart`
