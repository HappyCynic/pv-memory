# Spec Delta: claude-code-plugin

## Purpose
The Claude Code plugin keeps Claude Code reading from and writing to pv-memory: it bundles the protocol skill with a SessionStart hook that asks for memory context and a Stop hook that nudges a write when the user said something durable and nothing was recorded.

## ADDED Requirements

### Requirement: Session start context
WHEN a Claude Code session starts with the plugin installed, THE SYSTEM SHALL add context telling Claude to call `memory_context` with the client name from `PV_MEMORY_CLIENT`, or `claude-code` when it is unset, and to follow the pv-memory-protocol skill; it SHALL name no server URL, token or deployment.

#### Scenario: Default client name
- **WHEN** the SessionStart hook runs without `PV_MEMORY_CLIENT`
- **THEN** it prints SessionStart additional context naming `memory_context (client: claude-code)`
- Proof: `test_claude_code_plugin__session_start_context__default_client_name`

#### Scenario: Client name from the environment
- **WHEN** the SessionStart hook runs with `PV_MEMORY_CLIENT=claude-code-work`
- **THEN** the context names `claude-code-work`
- Proof: `test_claude_code_plugin__session_start_context__client_name_from_the_environment`

### Requirement: Stop nudge
WHEN a turn ends, THE SYSTEM SHALL block the stop once, with a reason telling Claude to record the user's exact words with `memory_remember` or finish without writing, only if the latest user message looks durable and no pv-memory write tool was called after it; it SHALL never block when the hook is already active, and SHALL exit quietly on input or a transcript it cannot read.

#### Scenario: Durable and unrecorded
- **WHEN** the last user message is "From now on I prefer tea" and no write followed
- **THEN** the hook blocks with a reason naming `memory_remember`
- Proof: `test_claude_code_plugin__stop_nudge__durable_and_unrecorded`

#### Scenario: Already recorded
- **WHEN** a `memory_remember` call followed the durable message
- **THEN** the hook prints nothing
- Proof: `test_claude_code_plugin__stop_nudge__already_recorded`

#### Scenario: Never loops
- **WHEN** the hook input has `stop_hook_active: true`
- **THEN** the hook prints nothing
- Proof: `test_claude_code_plugin__stop_nudge__never_loops`

#### Scenario: Unreadable input ignored
- **WHEN** the hook input is not JSON or names a missing transcript
- **THEN** the hook exits 0 and prints nothing
- Proof: `test_claude_code_plugin__stop_nudge__unreadable_input_ignored`

### Requirement: Installable plugin
THE SYSTEM SHALL ship the plugin with a valid manifest, hooks that reference only scripts inside the plugin, a copy of the pv-memory-protocol skill identical to the repo's `skills/` copy, and a marketplace entry in the repository so the user can install it from the repo.

#### Scenario: Manifest and hooks valid
- **WHEN** the plugin's manifest, hooks file and the repository marketplace file are parsed
- **THEN** each is valid JSON, the marketplace lists the plugin by its manifest name, and every hook command points at a script that exists in the plugin
- Proof: `test_claude_code_plugin__installable_plugin__manifest_and_hooks_valid`

#### Scenario: Skill copy matches
- **WHEN** the plugin's skill is compared with `skills/pv-memory-protocol/SKILL.md`
- **THEN** they are identical
- Proof: `test_claude_code_plugin__installable_plugin__skill_copy_matches`
