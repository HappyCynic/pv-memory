# configuration Specification

## Purpose
Lets a user configure a deployment through an agent: read the current configuration over MCP, propose changes, approve each one through the review queue, and have approved changes validated, applied, attributed and live without a restart.

## Requirements

### Requirement: Read configuration
WHEN a client whose scope has `verdicts: true` calls `memory_config` with a handle, THE SYSTEM SHALL return the deployment's label list with its default label, each client's scope, the authority registry and the recall policies a user may set, together with the configuration's current revision; WHEN any other client calls it, THE SYSTEM SHALL refuse with an agent-readable refusal.

#### Scenario: Configuration returned
- **GIVEN** the template's configuration
- **WHEN** `claude` calls `memory_config` with its handle
- **THEN** the result lists the six template labels with `personal` as the default, every client's scope and every authority domain, and carries a revision
- Proof: `test_configuration__read_configuration__configuration_returned`

#### Scenario: Low-trust client refused
- **WHEN** `muse`, whose scope has `verdicts: false`, calls `memory_config`
- **THEN** the call is refused with rule `config_not_permitted`, naming the clients that may configure
- Proof: `test_configuration__read_configuration__low_trust_client_refused`

### Requirement: Propose a change
WHEN a client whose scope has `verdicts: true` calls `memory_configure` with a change and the user's words that asked for it, THE SYSTEM SHALL validate the change against the current configuration and, if it is valid, file it as a pending `config_change` review item and return its id and revision without applying it; WHEN the client may not configure, or the change is invalid, THE SYSTEM SHALL refuse with an agent-readable refusal that names the rule and the failing path.

#### Scenario: Proposal filed, not applied
- **WHEN** `claude` proposes adding label `kids` with the user's quote
- **THEN** the result carries a review id and revision, `memory_config` still lists six labels, and `memory_review` lists the proposal
- Proof: `test_configuration__propose_a_change__proposal_filed_not_applied`

#### Scenario: Invalid change refused
- **WHEN** a proposal gives a client a read label the deployment does not define
- **THEN** it is refused with rule `config_invalid`, naming the client's `read_labels` path and the undefined label, and nothing is filed
- Proof: `test_configuration__propose_a_change__invalid_change_refused`

#### Scenario: Unknown key refused
- **WHEN** an operation's key names a setting the config schema does not define, such as `authorities/email` instead of `authorities/domains/email`
- **THEN** the proposal is refused under `config_invalid`, naming the key and listing the settings defined at that level, and nothing is filed
- Proof: `test_configuration__propose_a_change__unknown_key_refused`

#### Scenario: Missing quote refused
- **WHEN** a proposal carries no `user_quote`
- **THEN** it is refused with rule `has_user_quote`, and nothing is filed
- Proof: `test_configuration__propose_a_change__missing_quote_refused`

### Requirement: Approval applies the change
WHEN `memory_verdict` approves a `config_change` item with the revision the user saw, THE SYSTEM SHALL re-validate the change against the configuration as it is now, apply it as one attributed changeset, and close the item; WHEN the revision is stale or the change no longer validates, THE SYSTEM SHALL refuse and leave the configuration unchanged. THE SYSTEM SHALL never apply a configuration change without such a verdict.

#### Scenario: Approved change applied
- **GIVEN** a pending proposal to add label `kids`
- **WHEN** the user approves it with the revision shown
- **THEN** `memory_config` lists `kids`, and the changeset names the proposing client, the approving client and the user's quote
- Proof: `test_configuration__approval_applies_the_change__approved_change_applied`

#### Scenario: Stale revision refused
- **GIVEN** a pending proposal whose target changed after it was shown
- **WHEN** a verdict carries the old revision
- **THEN** the verdict is refused with rule `stale_revision`, and the configuration is unchanged
- Proof: `test_configuration__approval_applies_the_change__stale_revision_refused`

#### Scenario: Skipped proposal not applied
- **WHEN** the user skips a pending proposal
- **THEN** the configuration is unchanged and the item stays pending
- Proof: `test_configuration__approval_applies_the_change__skipped_proposal_not_applied`

### Requirement: Own-scope changes flagged
WHEN a proposal would widen the read labels, write types or verdict permission of the client that proposed it, THE SYSTEM SHALL mark the review item `affects_proposer: true` and say so in the item's statement, so the user sees that a client is asking for more access for itself.

#### Scenario: Self-widening flagged
- **WHEN** `chatgpt` proposes adding `health` to its own read labels
- **THEN** the review item carries `affects_proposer: true` and its statement names `chatgpt` and `health`
- Proof: `test_configuration__own_scope_changes_flagged__self_widening_flagged`

### Requirement: Label removal blocked while in use
WHEN a proposal removes a label that any record still carries, THE SYSTEM SHALL refuse it with an agent-readable refusal that gives the number of records carrying the label and says to relabel them first; WHEN a proposal relabels records, THE SYSTEM SHALL file it as one `config_change` item listing every record it changes, and approving it SHALL supersede each record with a new one that has the same content and the new label, since records are never rewritten in place.

#### Scenario: Removal refused
- **GIVEN** three claims labelled `work`
- **WHEN** a proposal removes `work` from the label list
- **THEN** it is refused with rule `label_in_use`, giving the count 3 and naming relabeling as the allowed next step
- Proof: `test_configuration__label_removal_blocked_while_in_use__removal_refused`

#### Scenario: Relabel, then remove
- **GIVEN** three claims labelled `work`
- **WHEN** a relabel proposal moving them to `personal` is approved, and then a proposal removing `work` is filed and approved
- **THEN** each of the three claims is superseded by a new claim with the same value and label `personal`, attributed to the approval, current recall returns only the new claims, and the label list no longer has `work`
- Proof: `test_configuration__label_removal_blocked_while_in_use__relabel_then_remove`

#### Scenario: Default label protected
- **WHEN** a proposal removes the label that is the deployment's default
- **THEN** it is refused with rule `label_is_default`, saying to choose another default first
- Proof: `test_configuration__label_removal_blocked_while_in_use__default_label_protected`

### Requirement: Live configuration
WHEN a configuration change is applied, or a `_system/` config file is edited directly and the change feed reports it, THE SYSTEM SHALL use the new configuration for the next call without a restart; WHEN a direct edit does not validate, THE SYSTEM SHALL keep serving the last valid configuration and report the failing config and path.

#### Scenario: Approved scope change live
- **GIVEN** a running server where `claude` cannot read `work`
- **WHEN** a proposal adding `work` to `claude`'s read labels is approved
- **THEN** the next `memory_get` by `claude` on a `work` claim returns it, with no restart
- Proof: `test_configuration__live_configuration__approved_scope_change_live`

#### Scenario: Broken hand edit ignored
- **WHEN** a direct edit leaves the scopes config invalid
- **THEN** recall keeps using the last valid scopes, and `vault-check` and the watcher's log report `config_invalid` with the path
- Proof: `test_configuration__live_configuration__broken_hand_edit_ignored`

### Requirement: Domain clients are configured clients
WHEN a configuration change leaves an authority domain's `clients` naming a client the scopes config does not define, THE SYSTEM SHALL refuse it under `config_invalid`, naming the domain's `clients` path and the clients that are defined.

#### Scenario: Unknown client refused
- **WHEN** a proposal scopes a domain to `claude-wrok`
- **THEN** it is refused under `config_invalid`, naming `authorities/domains/<domain>/clients`, and nothing is filed
- Proof: `test_configuration__domain_clients_are_configured_clients__unknown_client_refused`

### Requirement: Relabel statement per operation
WHEN a proposal holds several relabel operations, THE SYSTEM SHALL list under each operation only the records that operation moves.

#### Scenario: Two relabels into one label
- **WHEN** a proposal relabels two records from `personal` to `soccer` and one from `family` to `soccer`
- **THEN** the statement says 2 records from personal and 1 from family, each with its own ids, and approving moves all three
- Proof: `test_configuration__relabel_statement_per_operation__two_relabels_into_one_label`

### Requirement: Unknown keys show a valid path
WHEN a configuration change names a key that does not exist, THE SYSTEM SHALL include in the refusal a corrected path when one can be found, else an example key for that configuration.

#### Scenario: Missing map level suggested
- **WHEN** a change sets `authorities/x/master` or `authority/authorities/x/master`
- **THEN** the refusal suggests `authorities/domains/x/master`
- Proof: `test_configuration__unknown_keys_show_a_valid_path__missing_map_level_suggested`

#### Scenario: Example key otherwise
- **WHEN** a change sets `policies/nonsense`
- **THEN** the refusal includes the example key `policies/recall/budget_tokens`
- Proof: `test_configuration__unknown_keys_show_a_valid_path__example_key_otherwise`
