# Delta for index

## ADDED Requirements

### Requirement: Embedder selection
WHERE an embedder is configured, THE SYSTEM SHALL select it by name from the available embedders, embed statements with its document form at index time and questions with its query form at recall time.

#### Scenario: Unknown embedder refused
- **WHEN** `PV_MEMORY_EMBEDDER` names an embedder that does not exist
- **THEN** opening it fails with an error that names it and lists the available embedders
- Proof: `test_index__embedder_selection__unknown_embedder_refused`

#### Scenario: Runtime not installed
- **WHEN** an embedder is selected whose runtime package is not installed
- **THEN** opening it fails with an error that names the install extra that provides it
- Proof: `test_index__embedder_selection__runtime_not_installed`

#### Scenario: No embedder means full text only
- **WHEN** `PV_MEMORY_EMBEDDER` is unset or `none`
- **THEN** the index holds no vectors and recall finds candidates by full-text search and entity links only
- Proof: `test_index__embedder_selection__no_embedder_means_full_text_only`

#### Scenario: Query and document prefixes applied
- **GIVEN** a model that expects different prefixes for queries and documents
- **WHEN** a statement is indexed and a question is recalled
- **THEN** the statement is embedded with the model's document prefix and the question with its query prefix
- Proof: `test_index__embedder_selection__query_and_document_prefixes_applied`

### Requirement: Embedder consistency
WHEN the configured embedder's name or dimension differs from the one that built the index's vectors, THE SYSTEM SHALL drop every vector and re-embed all records with the configured embedder, so vectors from two models are never compared.

#### Scenario: Model change re-embeds
- **GIVEN** an index whose vectors were built by one model
- **WHEN** the index is opened with a different model and the next indexing pass runs
- **THEN** every record's vector comes from the new model and the index records the new model's name and dimension
- Proof: `test_index__embedder_consistency__model_change_re_embeds`

### Requirement: Skills keyed by name
THE SYSTEM SHALL key a procedural record by its Agent Skills `name` in the index, the change feed and the port's `get`, since skills carry no `id` and the name matches the skill's folder; every other record SHALL stay keyed by its `id`.

#### Scenario: Skill added and deleted
- **WHEN** a skill is added to a vault in each sync mode, and later deleted
- **THEN** the change feed indexes it under its name, the port returns it by that name, and the deletion removes it from the index
- Proof: `test_index__skills_keyed_by_name__added_and_deleted`
