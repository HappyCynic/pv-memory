# core-architecture Specification

## Purpose
Core decides and front ends act. Only core and storage read or write stores or build records, front ends are thin calls into core, and every gate goes through the one rules engine with its closed check vocabulary.

## Requirements

### Requirement: Thin front ends
THE SYSTEM SHALL confine store access and record construction to `pv_memory.core` and `pv_memory.storage`. Adapters and jobs call core; they never parse a native format, open store files or build records.

#### Scenario: Adapter parses YAML
- **WHEN** a module under `adapters/` or `jobs/` imports `yaml` or `frontmatter`, or opens a file directly
- **THEN** the architecture test fails and names the module
- Proof: `test_core_architecture__thin_front_ends__adapter_yaml_import_fails`

### Requirement: Closed check vocabulary
THE SYSTEM SHALL evaluate every gate through one rules engine whose checks come from a closed enumeration, each returning pass, warn, block or override-recorded.

#### Scenario: Unknown check rejected
- **WHEN** a gate references a check name outside the enumeration
- **THEN** the engine raises at configuration time, not at request time
- Proof: `test_core_architecture__closed_check_vocabulary__unknown_check_rejected`
