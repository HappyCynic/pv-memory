# Entities

One note per person, organisation, place or project, filed by kind: `people/`, `orgs/`, `places/`, `projects/`. The file name is the entity's id, the one facts use as their subject (`jane-doe.md` for Jane Doe). The note is yours: write anything in it.

List other names for the entity, such as nicknames or the spellings a transcription tool produces, in Obsidian's `aliases` property:

```yaml
---
aliases: [Jon Doe, J. Doe]
---
```

A fact written under one of those names attaches to this entity, with no model involved. When pv-memory's matcher thinks a new name may be an existing entity, it asks you in the review (kind `alias`) and never merges on its own. Approving adds the name here, and creates the note if there is none.
