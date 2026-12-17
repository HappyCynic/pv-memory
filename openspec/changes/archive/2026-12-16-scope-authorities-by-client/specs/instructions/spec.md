# Spec Delta: instructions

## ADDED Requirements

### Requirement: Authority line follows client scope
WHEN a client's instructions are generated, THE SYSTEM SHALL list in the authority line only the domains that apply to that client.

#### Scenario: Scoped domain omitted
- **GIVEN** a domain scoped to another client
- **WHEN** instructions are generated for a client outside that scope
- **THEN** the authority line does not name the domain
- Proof: `test_instructions__generated_from_config__scoped_domain_omitted`
