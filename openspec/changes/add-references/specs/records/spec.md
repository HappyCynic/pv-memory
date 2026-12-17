# Spec Delta: records

## ADDED Requirements

### Requirement: Reference citations
THE SYSTEM SHALL allow an optional `references` list of `ref-` ids on semantic, quarantine, pin request and inbox note records, and SHALL write a Reference file under its domain's folder in the core store, or under the references folder named by id alone when the domain is not a plain slug or the store is encrypted.

#### Scenario: Cited references validate
- **WHEN** a claim with `references: [ref-…]` and the Reference it cites are checked against the records schema
- **THEN** both validate
- Proof: `test_records__reference_citations__cited_references_validate`

#### Scenario: Reference filed under its domain
- **WHEN** a Reference for `calendar` is written in files mode, and another in encrypted mode
- **THEN** the first is at `30-references/calendar/<id>.md` and the second at `30-references/<id>.md`
- Proof: `test_records__reference_citations__reference_filed_under_its_domain`
