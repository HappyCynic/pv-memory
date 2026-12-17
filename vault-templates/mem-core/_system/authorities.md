---
type: system-config
config: authorities
---
# Authority registry

Each domain has exactly one master: an MCP server, or an app with no server. pv-memory stores pointers and the user's preferences about a domain, never the domain's records.

`keywords` are the words, besides the domain's name, that put a question in the domain, so recall answers it with a hint to ask the master. The entries below are examples with generic server names. Each deployment replaces `master` with the name clients know its server by, and `read_tools` with that server's real tool names. Delete domains the deployment has no master for.

A domain whose master only some clients can reach (a work calendar that only the work account is connected to, say) lists them under `clients`, for example `clients: [claude-work]`. Other clients get no hints for it and do not see it in their instructions, though its blocked predicates are still never stored. Without `clients`, a domain applies to every client. `notes` reach clients in every hint for the domain: use them for fallbacks, such as where to look when the master has no answer.

```yaml
domains:
  email:
    keywords: [mail, inbox, message, messages]
    master: pim-server
    read_tools: [mail_search, mail_get]
    memory_may_store: [preference, reference]
    blocked_predicates: [email_body, email_attachment, email_address_of]
    gist_ttl_days: 0
  calendar:
    keywords: [appointment, meeting, event, schedule]
    master: pim-server
    read_tools: [calendar_list_events]
    memory_may_store: [preference, decision, reference]
    blocked_predicates: [event_time, event_location, attendee_of]
    gist_ttl_days: 1
  contacts:
    keywords: [contact, phone, address]
    master: pim-server
    read_tools: [contacts_search]
    memory_may_store: [relationship, preference, reference]
    blocked_predicates: [phone_number_of, email_of, address_of]
    gist_ttl_days: 30
  reminders:
    keywords: [reminder, todo, due]
    master: reminders-app
    memory_may_store: []
    blocked_predicates: [reminder_due, task_due]
    notes: An app with no MCP server; route reminders to the client's native integration.
  pantry:
    keywords: [stock, fridge, freezer, groceries]
    master: inventory-server
    read_tools: [stock_list]
    memory_may_store: [preference, procedure, reference]
    blocked_predicates: [in_stock, quantity_of, expires_on]
    gist_ttl_days: 0
  recipes:
    keywords: [recipe, cook]
    master: recipe-app
    memory_may_store: [preference]
    blocked_predicates: [recipe_content]
    notes: An app with no MCP server; link recipes by name only.
  trips:
    keywords: [trip, flight, hotel, itinerary, booking]
    master: travel-server
    read_tools: [list_trips]
    memory_may_store: [preference, decision, reference]
    blocked_predicates: [itinerary_segment, booking_reference]
    gist_ttl_days: 7
```
