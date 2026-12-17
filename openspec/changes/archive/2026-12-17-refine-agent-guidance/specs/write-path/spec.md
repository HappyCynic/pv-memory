# Spec Delta: write-path

## ADDED Requirements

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
