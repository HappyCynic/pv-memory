"""Client identity (ADR-006): who a call acts as, decided in core from what the adapter passes.

A client names itself on each call. A scope may also name a credential with `credential_ref`; the secret is read
from the server environment variable of that name, or from the file named by `<credential_ref>_FILE` (Docker
secrets). A call that presents a credential acts as the client whose secret it matches, whatever name it claims;
a call claiming a client whose scope names a credential must present it. Secrets are compared in constant time
and never logged, journalled or returned.
"""
from __future__ import annotations

import hmac
import logging
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pv_memory.core.recall import Refused
from pv_memory.core.rules import Check, CheckFn, Outcome, Refusal, Result, RulesEngine

log = logging.getLogger("pv_memory.identity")


def secret(ref: str, environ: Mapping[str, str] | None = None) -> str | None:
    """The secret `ref` names: the variable itself, else the file `<ref>_FILE` names. Empty reads as missing."""
    environ = os.environ if environ is None else environ
    value = environ.get(ref)
    if not value and (path := environ.get(f"{ref}_FILE")):
        try:
            value = Path(path).read_text(encoding="utf-8")
        except OSError:
            value = None
    value = (value or "").strip()
    return value or None


def _clients(scopes: Mapping[str, Any]) -> Mapping[str, Mapping[str, Any]]:
    return scopes.get("clients") or {}


def missing_secrets(scopes: Mapping[str, Any], environ: Mapping[str, str] | None = None) -> list[str]:
    """The `credential_ref` names whose secret is missing or empty, by name only."""
    refs = {scope["credential_ref"] for scope in _clients(scopes).values() if scope.get("credential_ref")}
    return sorted(ref for ref in refs if secret(ref, environ) is None)


def report_missing(scopes: Mapping[str, Any], environ: Mapping[str, str] | None = None) -> list[str]:
    """Log each missing secret by name at startup. Calls claiming those clients are refused until it is set."""
    missing = missing_secrets(scopes, environ)
    for ref in missing:
        clients = sorted(c for c, s in _clients(scopes).items() if s.get("credential_ref") == ref)
        log.warning("secret %s is not set; calls claiming %s are refused with credential_required",
                    ref, ", ".join(clients))
    return missing


def _credential_required(ctx: Mapping[str, Any]) -> Result:
    if ctx["matched"] is None and ctx["claimed_requires"]:
        return Result(Check.CREDENTIAL_REQUIRED, Outcome.BLOCK,
                      f"{ctx['claimed']} must present its credential on every call")
    return Result(Check.CREDENTIAL_REQUIRED, Outcome.PASS)


def _unknown_credential(ctx: Mapping[str, Any]) -> Result:
    if ctx["presented"] and ctx["matched"] is None:
        return Result(Check.UNKNOWN_CREDENTIAL, Outcome.BLOCK, "the bearer credential matches no configured client")
    return Result(Check.UNKNOWN_CREDENTIAL, Outcome.PASS)


IDENTITY_CHECKS: Mapping[Check, CheckFn] = {
    Check.UNKNOWN_CREDENTIAL: _unknown_credential,
    Check.CREDENTIAL_REQUIRED: _credential_required,
}
_ENGINE = RulesEngine(IDENTITY_CHECKS)
_GATE = _ENGINE.gate("identity", ["unknown_credential", "credential_required"])


def _matching(scopes: Mapping[str, Any], bearer: str, environ: Mapping[str, str] | None) -> str | None:
    """The client whose secret equals `bearer`. Every configured secret is compared, in constant time."""
    found = None
    for client, scope in sorted(_clients(scopes).items()):
        ref = scope.get("credential_ref")
        value = secret(ref, environ) if ref else None
        if value is not None and hmac.compare_digest(value.encode(), bearer.encode()) and found is None:
            found = client
    return found


def resolve(scopes: Mapping[str, Any], *, claimed: str, bearer: str | None,
            environ: Mapping[str, str] | None = None) -> str:
    """The client a call acts as. Refuses an unknown credential, and a missing one where the scope needs it."""
    bearer = (bearer or "").strip() or None
    matched = _matching(scopes, bearer, environ) if bearer else None
    scope = _clients(scopes).get(claimed) or {}
    decision = _ENGINE.evaluate(_GATE, {"presented": bearer is not None, "matched": matched, "claimed": claimed,
                                        "claimed_requires": bool(scope.get("credential_ref"))})
    if not decision.allowed:
        refused = next(r for r in decision.results if r.outcome is Outcome.BLOCK)
        raise Refused(_refusal(refused, scopes))
    return matched or claimed


def _refusal(result: Result, scopes: Mapping[str, Any]) -> Refusal:
    open_clients = tuple(sorted(c for c, s in _clients(scopes).items() if not s.get("credential_ref")))
    if result.check is Check.UNKNOWN_CREDENTIAL:
        return Refusal(rule=result.check.value, message="The bearer credential on this call matches no client "
                       "configured on this server.", allowed=open_clients,
                       instruction="Tell the user the credential was not accepted. Do not retry with another "
                                   "client's credential or name.")
    return Refusal(rule=result.check.value, message=f"Client {result.reason}; this call presented none that "
                   "matches.", allowed=open_clients,
                   instruction="Tell the user this client needs its configured credential. Do not retry under "
                               "another client's name.")


def bearer_of(headers: Mapping[str, str] | None) -> str | None:
    """The bearer value of an Authorization header, or None."""
    if not headers:
        return None
    value = next((v for k, v in headers.items() if k.lower() == "authorization"), "")
    scheme, _, token = value.partition(" ")
    return token.strip() or None if scheme.lower() == "bearer" else None


def scope_of(scopes: Mapping[str, Any], client: str) -> Mapping[str, Any]:
    """A client's scope for a write. A name the scopes config does not define is refused by `scope_allows`,
    listing the configured clients; every name is treated alike, with no client or plan special-cased."""
    clients = _clients(scopes)
    if client not in clients:
        raise Refused(Refusal(rule=Check.SCOPE_ALLOWS.value,
                              message=f"{client!r} is not a client in this deployment's scopes config.",
                              allowed=tuple(sorted(clients)),
                              instruction="Tell the user this client is not configured. Do not retry under another "
                                          "client's name."))
    return clients[client]
