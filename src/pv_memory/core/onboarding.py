# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Onboarding (add-onboarding): the generated `onboarding` prompt and whether a deployment still needs it.

The prompt is generated from the configuration and the calling client's scope, like client instructions, never
fixed text with deployment values in it. It walks the agent through the topics one at a time; each answer becomes a
`memory_configure` proposal the user approves in `memory_review`.

A deployment is onboarding-pending while its configuration is exactly what the template shipped: the template's
scopes config carries `onboarding_template_rev`, the revision of the three configs without that marker. Any approved
proposal (which also removes the marker) or hand edit changes the configs, and the status goes away.
"""
from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

from pv_memory.core import configuration, identity
from pv_memory.core import labels as label_list
from pv_memory.core.recall import Memory, Refused

MARKER = "onboarding_template_rev"
TOPICS = (
    ("Which clients you use, and whether to configure each one (a client also needs a bearer token that lists it in "
    "the server's config file, config/pv-memory.yaml, which only the person running the server can change)"),
    ("Any restrictions on each client: read-only, quarantine-only, which kinds of memory it may write, and whether it "
    "may record your approvals"),
    "What each client keeps in its own built-in memory (built_in_memory: keep_out or allowed)",
    "The kinds of information you want kept apart, as sensitivity labels, and which is the default",
    ("Who may read what: each client's read labels, and for a client limited to some labels (a work account, say), "
    "which label its unlabelled writes default to (its default_label)"),
    "Which servers or apps own which domains (calendar, contacts, pantry and so on), so memory points to them",
    "How much memory to bring into a conversation and how sure recall must be before answering",
    ("Installing each client's account-level instructions: once the changes are approved, give the user each "
     "client's generated instructions to paste into that client's account, project or custom instructions, and "
     "again whenever a change touches that client (its instructions' revision changes)"),
)


def template_rev(configs: Mapping[str, Any]) -> str:
    """The configs' revision without the onboarding marker."""
    stripped = copy.deepcopy(dict(configs))
    (stripped.get("scopes") or {}).pop(MARKER, None)
    return configuration.config_rev(stripped)


def pending(memory: Memory) -> bool:
    current = configuration.snapshot(memory)
    marker = current.configs["scopes"].get(MARKER)
    return bool(marker) and marker == template_rev(current.configs)


def _client_line(name: str, scope: Mapping[str, Any]) -> str:
    writes = ", ".join(scope.get("may_write") or []) or "nothing"
    reads = ", ".join(scope.get("read_labels") or []) or "nothing"
    approvals = "may" if scope.get("verdicts") else "may not"
    default = f", unlabelled writes default to {scope['default_label']}" if scope.get("default_label") else ""
    return (f"- {name}: write mode {scope.get('write_mode')}, may write {writes}, reads {reads}, {approvals} record "
            f"approvals, built-in memory: {scope.get('built_in_memory', 'keep_out')}{default}")


def prompt(memory: Memory, client: str) -> str:
    """The onboarding prompt for a client. A client that may not record verdicts gets a short refusal text."""
    current = configuration.snapshot(memory)
    scopes = current.configs["scopes"]
    if not identity.scope_of(scopes, client).get("verdicts"):
        allowed = configuration.judges(scopes)
        return (f"Onboarding configures memory, so it needs a client that may record the user's approvals. "
                f"{client} may not; these clients may: {', '.join(allowed) or 'none'}. Tell the user to start "
                "onboarding from one of them.")
    labels = label_list.from_scopes(scopes)
    clients = scopes.get("clients") or {}
    domains = current.configs["authorities"].get("domains") or {}
    recall_policy = current.configs["policies"].get("recall") or {}
    lines = [
        ("You are helping the user set up pv-memory, their shared memory across assistants. Ask one topic at a time, "
        "in plain words, and wait for the answer. Restate each answer as a configuration change and file it with "
        "memory_configure, with the user's exact words in user_quote. Nothing changes until the user approves it: "
        "then call memory_review, show the proposal, and record their answer with memory_verdict and the rev you "
        "showed. Never infer approval from the conversation. Skip a topic when the user is happy with what is there."),
        "",
        f"Configuration revision {current.rev}. Topics:",
        *[f"{i}. {t}" for i, t in enumerate(TOPICS, 1)],
        "",
        "Clients configured now:",
        *[_client_line(name, scope) for name, scope in sorted(clients.items())],
        "",
        f"Sensitivity labels (default for unlabelled items: {labels.default}):",
        *[f"- {name}: {description}" for name, description in labels.descriptions.items()],
        "",
        "Domains owned by other servers or apps:",
        *([f"- {name}: {entry.get('master')}" for name, entry in sorted(domains.items())] or ["- none"]),
        "",
        (f"Recall: up to {recall_policy.get('budget_tokens', 1500)} tokens per answer; recall abstains below a "
        f"relevance of {recall_policy.get('answer_threshold', 0.7)}."),
        "",
        ("Changes are lists of operations, one example per configuration: a label {\"op\": \"add\", \"key\": "
        "\"scopes/labels/kids\", \"value\": \"About the children.\"}; a client setting {\"op\": \"set\", \"key\": "
        "\"scopes/clients/<client>/built_in_memory\", \"value\": \"allowed\"}; a domain {\"op\": \"add\", \"key\": "
        "\"authorities/domains/<domain>\", \"value\": {\"master\": \"<server>\", \"memory_may_store\": [\"preference\"], "
        "\"blocked_predicates\": []}}; a recall policy {\"op\": \"set\", \"key\": \"policies/recall/budget_tokens\", "
        "\"value\": 1500}. Call memory_config to see the current values. When the user adds a client, tell "
        "them it also needs a bearer token listing it in the server's config file; memory cannot change that file."),
        "",
        ("Account-level instructions, generated from each client's scope, labels and pins (read each one's resource "
         "for the text to paste; the revision changes whenever a change affects it):"),
        *[_instructions_line(memory, name) for name in sorted(clients)],
    ]
    return "\n".join(lines)


def _instructions_line(memory: Memory, client: str) -> str:
    from pv_memory.core.instructions import for_memory

    made = for_memory(memory, client)
    fit = "" if made.fits else f" (over its {made.max_chars}-character budget by {len(made.text) - made.max_chars})"
    return f"- {client}: memory://instructions/{client}, revision {made.rev}{fit}"


def hint(client: str) -> str:
    """What `onboarding: pending` asks of the agent, carried with it in memory_context."""
    return (f"This deployment still has the template's configuration. Offer the user the onboarding conversation: "
            f"call memory_config and follow its onboarding_guide (the same text as the `onboarding` prompt, client "
            f"{client!r}), asking its questions one at a time; each answer becomes a memory_configure proposal the "
            "user approves in memory_review. This sets up clients, labels and access; it is not about remembering "
            "facts. Each client also needs a bearer token that lists its name, set by whoever runs the server.")


def status(memory: Memory, client: str) -> str | None:
    """`pending` for a client that may configure a deployment still as the template shipped it, else None."""
    try:
        may = bool(identity.scope_of(memory.config("scopes"), client).get("verdicts"))
    except Refused:
        return None
    return "pending" if may and pending(memory) else None


__all__ = ["MARKER", "pending", "prompt", "status", "template_rev"]
