# Inbox

Write quick notes here from any device, one fact per line, in your own words. A client you trust records them, asks you to approve or reject each note, and pv-memory files settled notes in `_settled/<year>/`. Shared “Memory candidates” blocks from read-only clients land here too.

A note a client drafted for you, from a document, transcript or tool output, carries front matter like this:

```yaml
---
drafted_by: claude
source_kind: transcript      # document, tool_output, email, web, other_person or transcript
about: Project kickoff with Acme Corp
---
```

Facts recorded from a drafted note are held until you approve the note. Edit or delete lines first; a fact whose line is no longer in the note is rejected when you approve. Paste a draft from another tool with the same front matter to get the same treatment. Rejecting any note withdraws every fact recorded from it.

pv-memory adds `ingested` and `id` to a note's front matter; the `id` keeps each fact linked to its note after the note moves.
