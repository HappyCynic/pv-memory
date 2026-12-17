# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Client identity (ADR-020): the client a call claims, allowed by the call's bearer token.

A client names itself on each call (memory_context's `client`, or the client a handle was minted for). The token the
call presented (see core/access.py) lists the client names it may claim; a claimed name outside that list is refused
through the rules engine, with a refusal that names the client and the names the token allows, never the token. A
call that reached a tool without any token (outside the HTTP path) is refused the same way, so the server fails
closed. The token never decides the client: the claimed name does, within the token's list.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pv_memory.core.recall import Refused
from pv_memory.core.rules import Check, CheckFn, Outcome, Refusal, Result, RulesEngine


def _token_allows_client(ctx: Mapping[str, Any]) -> Result:
    allowed = ctx.get("allowed")
    if allowed is None:
        return Result(Check.TOKEN_ALLOWS_CLIENT, Outcome.BLOCK, "no bearer token reached this call")
    if ctx["claimed"] not in allowed:
        return Result(Check.TOKEN_ALLOWS_CLIENT, Outcome.BLOCK, f"this token does not allow {ctx['claimed']}")
    return Result(Check.TOKEN_ALLOWS_CLIENT, Outcome.PASS)


IDENTITY_CHECKS: Mapping[Check, CheckFn] = {Check.TOKEN_ALLOWS_CLIENT: _token_allows_client}
_ENGINE = RulesEngine(IDENTITY_CHECKS)
_GATE = _ENGINE.gate("identity", ["token_allows_client"])


def resolve(*, claimed: str, allowed: frozenset[str] | None) -> str:
    """The client a call acts as: the claimed name, when the call's token allows it. `allowed` is the token's client
    list, or None when no token reached the call."""
    decision = _ENGINE.evaluate(_GATE, {"claimed": claimed, "allowed": allowed})
    if decision.allowed:
        return claimed
    names = tuple(sorted(allowed or ()))
    message = (f"This call's bearer token does not allow the client {claimed!r}."
               if allowed is not None else "This call carried no bearer token, so it may act as no client.")
    if allowed is None or not names:
        instruction = ("Tell the user this client is not allowed through this connection. Do not retry under "
                       "another client's name or work around this limit.")
    elif len(names) == 1:  # the only name this connection can claim: using it impersonates no one
        instruction = f"This connection's client name is {names[0]}. Call again with client {names[0]}."
    else:
        instruction = (f"Ask the user which of these names this client is ({', '.join(names)}), then use that one. "
                       "Do not guess.")
    raise Refused(Refusal(rule=Check.TOKEN_ALLOWS_CLIENT.value, message=message, allowed=names,
                          instruction=instruction))


def scope_of(scopes: Mapping[str, Any], client: str) -> Mapping[str, Any]:
    """A client's scope for a write. A name the scopes config does not define is refused by `scope_allows`,
    listing the configured clients; every name is treated alike, with no client or plan special-cased."""
    clients = scopes.get("clients") or {}
    if client not in clients:
        raise Refused(Refusal(rule=Check.SCOPE_ALLOWS.value,
                              message=f"{client!r} is not a client in this deployment's scopes config.",
                              allowed=tuple(sorted(clients)),
                              instruction="Tell the user this client is not configured. Do not retry under another "
                                          "client's name."))
    return clients[client]
