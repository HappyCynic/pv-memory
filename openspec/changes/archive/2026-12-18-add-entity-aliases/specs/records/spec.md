# Spec Delta: records

## ADDED Requirements

### Requirement: Entity and alias proposal records
THE SYSTEM SHALL read each note under the entities folder as an `entity` record whose id is its slug, with `kind`, `name` and `aliases`, and SHALL store alias proposals as `alias_proposal` records with the alias, the entity, a review status and a label.

#### Scenario: Hub note read as an entity
- **WHEN** the vault holds `10-semantic/entities/people/john-doe.md` with `aliases: [Jon Doe, J. Doe]`
- **THEN** it reads as an entity `john-doe` of kind `people` whose aliases normalize to `jon-doe` and `j-doe`, and it validates against the records schema
- Proof: `test_records__entity_and_alias_proposal_records__hub_note_read_as_an_entity`

#### Scenario: Alias proposal validates
- **WHEN** an alias proposal record is checked against the records schema
- **THEN** it validates, and one without `entity` does not
- Proof: `test_records__entity_and_alias_proposal_records__alias_proposal_validates`
