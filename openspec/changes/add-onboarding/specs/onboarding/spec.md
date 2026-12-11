# Spec Delta: onboarding

## Purpose
Gets a new user from a running server to a configuration that matches how they want to use memory: short deployment docs for the server, then a guided conversation with an agent whose answers become configuration proposals the user approves.

## ADDED Requirements

### Requirement: Onboarding prompt
THE SYSTEM SHALL offer an `onboarding` MCP prompt whose text is generated from the deployment's current configuration and the calling client's scope, and that tells the agent to ask the user one topic at a time how they want to use memory, to restate each answer as a configuration proposal through `memory_configure`, and to have the user approve each one through `memory_review`.

#### Scenario: Prompt generated from configuration
- **GIVEN** the template's configuration
- **WHEN** a client gets the `onboarding` prompt
- **THEN** the text names the current clients, labels and authority domains, lists the topics (which clients to configure, any restrictions on each, what each keeps in its own built-in memory, kinds of information and their labels, who may read what, which servers own which domains, recall policies), names `memory_configure` and `memory_review`, and contains no deployment's hostnames or server URLs
- Proof: `test_onboarding__onboarding_prompt__prompt_generated_from_configuration`

#### Scenario: Built-in memory asked per client
- **GIVEN** the template's configuration, where `claude` has `built_in_memory: allowed` and the other clients leave it unset
- **WHEN** a client gets the `onboarding` prompt
- **THEN** the text gives each client's current built-in memory choice (`claude` allowed, the others keep out) and its restrictions, and tells the agent to ask the user about both for each client
- Proof: `test_onboarding__onboarding_prompt__built_in_memory_asked_per_client`

#### Scenario: Account instructions listed
- **WHEN** a client gets the `onboarding` prompt
- **THEN** its last topic is installing each client's account-level instructions, and it lists each client with `memory://instructions/<client>` and the current revision of that client's instructions
- Proof: `test_onboarding__onboarding_prompt__account_instructions_listed`

#### Scenario: Prompt follows the configuration
- **WHEN** an approved proposal adds label `kids` and the prompt is fetched again
- **THEN** the new text names `kids`
- Proof: `test_onboarding__onboarding_prompt__prompt_follows_the_configuration`

#### Scenario: Prompt refused to low-trust clients
- **WHEN** a client whose scope has `verdicts: false` asks for the prompt
- **THEN** it gets a short text saying onboarding needs a client that may record verdicts, naming which clients may
- Proof: `test_onboarding__onboarding_prompt__prompt_refused_to_low_trust_clients`

### Requirement: Onboarding status
WHILE the deployment's configuration has not been changed through an approved proposal or a direct edit since it was created from the template, THE SYSTEM SHALL include `onboarding: "pending"` in `memory_context` results for clients that may configure; after that it SHALL leave the field out.

#### Scenario: Fresh deployment flagged
- **GIVEN** a core store created from the template and never configured
- **WHEN** `claude` calls `memory_context`
- **THEN** the result has `onboarding: "pending"`
- Proof: `test_onboarding__onboarding_status__fresh_deployment_flagged`

#### Scenario: Configured deployment not flagged
- **WHEN** any configuration proposal has been approved
- **THEN** `memory_context` results have no `onboarding` field
- Proof: `test_onboarding__onboarding_status__configured_deployment_not_flagged`

### Requirement: Deployment quick start
THE SYSTEM SHALL ship a deployment quick start that covers only building or pulling the image, choosing the compose files for a sync mode, the `.env` settings the server and scheduler read, mounting or syncing the stores, and connecting a first client, and that ends by pointing to the onboarding conversation; every `PV_MEMORY_` setting the code reads SHALL appear in the quick start and in `.env.example`.

#### Scenario: Settings documented
- **WHEN** the test suite scans the source for `PV_MEMORY_` settings
- **THEN** each one appears in the quick start and in `.env.example`, and none appears in either that the code no longer reads
- Proof: `test_onboarding__deployment_quick_start__settings_documented`

#### Scenario: Quick start hands off to onboarding
- **WHEN** the quick start is read
- **THEN** its last step names the `onboarding` prompt and says configuration continues there, and it contains no client-to-label table
- Proof: `test_onboarding__deployment_quick_start__quick_start_hands_off_to_onboarding`
