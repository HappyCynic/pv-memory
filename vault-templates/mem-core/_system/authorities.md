---
type: system-config
config: authorities
---
# Authority registry

Each domain has exactly one master: an MCP server, or an app with no server. pv-memory stores pointers and the user's preferences about a domain, never the domain's records.

The entries below are examples with generic server names. Each deployment replaces `master` with the name clients know its server by, and `read_tools` with that server's real tool names. Delete domains the deployment has no master for.

```yaml
domains:
  email:
    master: pim-server
    read_tools: [mail_search, mail_get]
    memory_may_store: [preference, reference]
    blocked_predicates: [email_body, email_attachment, email_address_of]
    gist_ttl_days: 0
  calendar:
    master: pim-server
    read_tools: [calendar_list_events]
    memory_may_store: [preference, decision, reference]
    blocked_predicates: [event_time, event_location, attendee_of]
    gist_ttl_days: 1
  contacts:
    master: pim-server
    read_tools: [contacts_search]
    memory_may_store: [relationship, preference, reference]
    blocked_predicates: [phone_number_of, email_of, address_of]
    gist_ttl_days: 30
  reminders:
    master: reminders-app
    memory_may_store: []
    blocked_predicates: [reminder_due, task_due]
    notes: An app with no MCP server; route reminders to the client's native integration.
  pantry:
    master: inventory-server
    read_tools: [stock_list]
    memory_may_store: [preference, procedure, reference]
    blocked_predicates: [in_stock, quantity_of, expires_on]
    gist_ttl_days: 0
  recipes:
    master: recipe-app
    memory_may_store: [preference]
    blocked_predicates: [recipe_content]
    notes: An app with no MCP server; link recipes by name only.
  trips:
    master: travel-server
    read_tools: [list_trips]
    memory_may_store: [preference, decision, reference]
    blocked_predicates: [itinerary_segment, booking_reference]
    gist_ttl_days: 7
```
