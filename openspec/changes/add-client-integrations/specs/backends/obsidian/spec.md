# Spec Delta: backends/obsidian

## ADDED Requirements

### Requirement: Dashboard install
WHEN `PV_MEMORY_OBSIDIAN_DASHBOARDS` is `install`, THE SYSTEM SHALL have the flusher install each shipped dashboard missing from the core store's `_system/dashboards/` as one attributed changeset, and SHALL never overwrite a dashboard file that exists, whatever its contents; WHEN the setting is unset, no dashboard is written.

#### Scenario: Missing dashboards installed when opted in
- **WHEN** the setting is `install`, the store holds one of the four dashboards edited by the user, and the flusher runs
- **THEN** the three missing dashboards are written in one changeset whose trailers include `Refs: dashboards` and `Client: pv-memory`, and the user's edited dashboard is unchanged
- Proof: `test_obsidian__dashboard_install__missing_dashboards_installed_when_opted_in`

#### Scenario: Nothing installed by default
- **WHEN** the setting is unset and the flusher runs on a store without dashboards
- **THEN** no dashboard is written and no changeset is made for them
- Proof: `test_obsidian__dashboard_install__nothing_installed_by_default`
