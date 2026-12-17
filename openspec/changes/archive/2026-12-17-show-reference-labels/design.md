# Design: show-reference-labels

## The entry
`reference_entry(memory, ref_id, read_labels)`:
- returns `{domain, label}` when the Reference row exists and its label is within `read_labels`;
- otherwise returns `{found: false}`.

The same check serves review, recall, search and context. `memory_get` keeps its own longer form, which includes `external_id`.

## The table and the budget
`_fill(scored, budget, table)` builds the table as it goes. For each candidate item:
1. Work out the entries the item would add: the ids it cites that are not yet in the table.
2. Its cost is `tokens(item)` plus `tokens({id: entry})` for each new entry.
3. If the item fits, add it and its entries. If it doesn't, leave both out.

So the table never holds a reference that no returned item cites, and the budget's total includes the table. `search` has no budget, so it adds the entries of every returned item.

## Responses
- `RecallResult` gains `references: dict[str, dict]`. `to_dict` adds it only when non-empty.
- `Context` gains the same field, built from the pinned and hot items it returns.

## Review
The inbox branch of `review` adds `references` as a list, in the note's order. Each entry is `{id, domain, label}` or `{id, found: false}`. The review revision is unchanged: references already count in `inbox_rev`.
