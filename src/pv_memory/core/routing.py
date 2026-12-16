# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Routing: where an item that went through the write gate goes (design: Write path, routing table).

Routing reads the gate's decision and adds no checks of its own: every block is a refusal naming its check
(a mastered predicate answers with an authority hint instead), third-party sources and instruction patterns go
to quarantine, a client scoped to quarantine always lands there, a quote found only in client-drafted inbox notes
is held for the note's verdict, an overridden missing quote is held for the user's ratification, and the user's own words become a pin request or a semantic claim.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pv_memory.core.rules import Check, Decision, Outcome


class Route(StrEnum):
    SEMANTIC = "semantic"
    PIN_REQUEST = "pin_request"
    QUARANTINE = "quarantine"
    HELD = "held"
    REFUSED = "refused"
    AUTHORITY = "authority"


@dataclass(frozen=True)
class Routed:
    route: Route
    check: Check | None = None
    reason: str = ""

    @property
    def stored(self) -> bool:
        return self.route not in (Route.REFUSED, Route.AUTHORITY)


def needs(write_mode: str, pin_request: bool) -> str:
    """The record kind a client's scope must allow for an item: quarantine for a client scoped to quarantine,
    else a pin request or a semantic claim."""
    if write_mode == "quarantine":
        return "quarantine"
    return "pin_request" if pin_request else "semantic"


def route(decision: Decision, *, write_mode: str, pin_request: bool) -> Routed:
    by_check = {r.check: r for r in decision.results}
    for result in decision.results:
        if result.outcome is Outcome.BLOCK:
            if result.check is Check.NOT_MASTERED:
                return Routed(Route.AUTHORITY, result.check, result.reason)
            return Routed(Route.REFUSED, result.check, result.reason)
    pattern = by_check.get(Check.NO_INSTRUCTION_PATTERN)
    if pattern is not None and pattern.outcome is Outcome.WARN:
        return Routed(Route.QUARANTINE, Check.NO_INSTRUCTION_PATTERN, pattern.reason)
    source = by_check.get(Check.FIRST_PARTY_SOURCE)
    if source is not None and source.outcome is Outcome.WARN:
        return Routed(Route.QUARANTINE, Check.FIRST_PARTY_SOURCE, source.reason)
    if write_mode == "quarantine":
        return Routed(Route.QUARANTINE, Check.SCOPE_ALLOWS, "the client's scope sends its writes to quarantine")
    drafted = by_check.get(Check.USER_AUTHORED)
    if drafted is not None and drafted.outcome is Outcome.WARN:
        return Routed(Route.HELD, Check.USER_AUTHORED, drafted.reason)
    quote = by_check.get(Check.HAS_USER_QUOTE)
    if quote is not None and quote.outcome is Outcome.OVERRIDE:
        return Routed(Route.HELD, Check.HAS_USER_QUOTE, quote.reason)
    return Routed(Route.PIN_REQUEST if pin_request else Route.SEMANTIC)
