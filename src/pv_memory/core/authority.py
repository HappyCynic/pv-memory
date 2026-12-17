# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Authority hints: which domains another server masters, and what to tell a client that asks about one.

The registry is the `authorities` config in the core store. Core reads it from the index, where the watcher
caches it whenever the change feed reports an edit, so a new domain takes effect without a restart.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pv_memory.core import text


@dataclass(frozen=True)
class Domain:
    name: str
    master: str
    read_tools: tuple[str, ...]
    memory_may_store: tuple[str, ...]
    blocked_predicates: frozenset[str]
    keywords: tuple[str, ...]
    notes: str | None
    clients: frozenset[str] | None = None  # None: every client
    gist_ttl_days: int | None = None

    def serves(self, client: str) -> bool:
        return self.clients is None or client in self.clients

    @property
    def stores_references(self) -> bool:
        return "reference" in self.memory_may_store

    def words(self) -> frozenset[str]:
        """Stemmed words that put a query in this domain: its name and its keywords."""
        return frozenset(w for phrase in (self.name, *self.keywords) for w in text.words(phrase))


@dataclass(frozen=True)
class Hint:
    domain: str
    server: str
    reason: str
    action: str

    def to_dict(self) -> dict[str, str]:
        return {"domain": self.domain, "server": self.server, "reason": self.reason, "action": self.action}


class Registry:
    def __init__(self, domains: Sequence[Domain]):
        self.domains = tuple(domains)

    @classmethod
    def from_config(cls, config: Mapping[str, Any] | None) -> Registry:
        domains = []
        for name, entry in sorted(((config or {}).get("domains") or {}).items()):
            domains.append(Domain(
                name=name,
                master=str(entry["master"]),
                read_tools=tuple(entry.get("read_tools") or ()),
                memory_may_store=tuple(entry.get("memory_may_store") or ()),
                blocked_predicates=frozenset(entry.get("blocked_predicates") or ()),
                keywords=tuple(entry.get("keywords") or ()),
                notes=entry.get("notes"),
                clients=frozenset(entry["clients"]) if entry.get("clients") is not None else None,
                gist_ttl_days=int(entry["gist_ttl_days"]) if entry.get("gist_ttl_days") is not None else None,
            ))
        return cls(domains)

    def for_client(self, client: str) -> Registry:
        """The domains this client can reach: those that name it, and those that name no clients."""
        return Registry([d for d in self.domains if d.serves(client)])

    @property
    def blocked_predicates(self) -> frozenset[str]:
        return frozenset(p for d in self.domains for p in d.blocked_predicates)

    def classify(self, query: str) -> list[Domain]:
        """Domains the query falls in, by its words."""
        asked = set(text.words(query))
        return [d for d in self.domains if asked & d.words()]

    def hints(self, query: str) -> list[Hint]:
        return [hint(d) for d in self.classify(query)]

    def summary(self) -> list[dict[str, Any]]:
        """Each mastered domain and where to ask, for the context bootstrap."""
        return [{"domain": d.name, "server": d.master, "read_tools": list(d.read_tools),
                 **({"notes": d.notes} if d.notes else {})} for d in self.domains]


def hint(domain: Domain, may_reference: bool = False) -> Hint:
    """What to tell a client about a domain. On a blocked write by a client that may write references
    (`may_reference`), a domain that stores them also names the alternative: cite the master's record."""
    stored = ", ".join(domain.memory_may_store) or "nothing"
    if domain.read_tools:
        action = (f"Call {domain.master} ({', '.join(domain.read_tools)}) before answering; "
                  f"memory holds {stored} only")
        if domain.notes:
            action += f". {domain.notes}"
    else:
        action = domain.notes or f"{domain.master} has no MCP server; use the client's own integration"
    if may_reference and domain.stores_references:
        action = (f"{action.rstrip('.')}. To keep the context, store the user's statement under another predicate "
                  f"and cite the record in references (domain {domain.name}, its id in {domain.master}).")
    return Hint(domain.name, domain.master, f"{domain.name} is mastered by {domain.master}", action)
