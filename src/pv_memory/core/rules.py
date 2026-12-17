# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The one rules engine, adapted from kanbanr's readiness engine.

Every gate asks the same question: what does this item lack against a list of checks?
Checks come from a closed vocabulary; an unknown check fails at configuration time.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Check(StrEnum):
    PHASE_ENABLED = "phase_enabled"
    SCOPE_ALLOWS = "scope_allows"
    NO_SECRET = "no_secret"
    NOT_MASTERED = "not_mastered"
    HAS_USER_QUOTE = "has_user_quote"
    FIRST_PARTY_SOURCE = "first_party_source"
    NO_INSTRUCTION_PATTERN = "no_instruction_pattern"
    VALID_NOW = "valid_now"
    NOT_QUARANTINED = "not_quarantined"
    IN_READ_SCOPE = "in_read_scope"
    NOT_SUPPRESSED = "not_suppressed"
    CORROBORATED = "corroborated"
    APPROVAL_CURRENT = "approval_current"
    EVAL_NON_INFERIOR = "eval_non_inferior"
    TOKEN_ALLOWS_CLIENT = "token_allows_client"
    LABEL_DEFINED = "label_defined"
    CONFIG_NOT_PERMITTED = "config_not_permitted"
    CONFIG_INVALID = "config_invalid"
    LABEL_IN_USE = "label_in_use"
    LABEL_IS_DEFAULT = "label_is_default"
    SCHEMA_VALID = "schema_valid"
    ATTACHMENTS_EXIST = "attachments_exist"
    STALE_REVISION = "stale_revision"
    REFS_MISSING = "refs_missing"
    INBOX_QUOTE_FOUND = "inbox_quote_found"
    USER_AUTHORED = "user_authored"
    REFERENCES_ALLOWED = "references_allowed"


class Outcome(StrEnum):
    PASS = "pass"
    WARN = "warn"
    BLOCK = "block"
    OVERRIDE = "override"


@dataclass(frozen=True)
class Result:
    check: Check
    outcome: Outcome
    reason: str = ""


@dataclass(frozen=True)
class Gate:
    name: str
    checks: tuple[Check, ...]
    warn_only: frozenset[Check] = field(default_factory=frozenset)
    overridable: frozenset[Check] = field(default_factory=frozenset)


@dataclass(frozen=True)
class Decision:
    gate: str
    results: tuple[Result, ...]

    @property
    def allowed(self) -> bool:
        return all(r.outcome is not Outcome.BLOCK for r in self.results)

    @property
    def lacking(self) -> list[Result]:
        return [r for r in self.results if r.outcome in (Outcome.BLOCK, Outcome.WARN)]


CheckFn = Callable[[Mapping[str, Any]], Result]


class RulesEngine:
    def __init__(self, registry: Mapping[Check, CheckFn]):
        self._registry = dict(registry)

    def gate(self, name: str, checks: list[str], warn_only: list[str] = (), overridable: list[str] = ()) -> Gate:  # type: ignore[assignment]
        """Build a gate from check names, rejecting names outside the vocabulary."""
        def parse(names: list[str]) -> tuple[Check, ...]:
            unknown = [n for n in names if n not in Check.__members__.values()]
            if unknown:
                raise ValueError(f"gate {name!r} uses unknown checks: {unknown}")
            return tuple(Check(n) for n in names)

        return Gate(name, parse(checks), frozenset(parse(list(warn_only))), frozenset(parse(list(overridable))))

    def evaluate(self, gate: Gate, ctx: Mapping[str, Any], override_reason: str | None = None) -> Decision:
        results: list[Result] = []
        for check in gate.checks:
            fn = self._registry.get(check)
            if fn is None:
                raise LookupError(f"no implementation registered for {check}")
            r = fn(ctx)
            if r.outcome is Outcome.BLOCK and check in gate.warn_only:
                r = Result(check, Outcome.WARN, r.reason)
            if r.outcome is Outcome.BLOCK and check in gate.overridable and override_reason:
                r = Result(check, Outcome.OVERRIDE, f"override recorded: {override_reason}")
            results.append(r)
        return Decision(gate.name, tuple(results))


# Read-side checks. Each reads a recall context:
#   window: (valid_from, valid_to) as dates after currency resolution; at: the date the mode reads at, or None
#   in historical mode; quarantined: bool; label: the record's sensitivity; read_labels: the client's scope;
#   record_id and suppressed: the user's suppressions; predicate and blocked_predicates: the authority registry;
#   approval: the approval state (approved, lapsed or unapproved) of a procedure or pin, or None for a type
#   without one; lapse_flagged: a lapsed approval is returned with a flag rather than withheld (pins).

def _valid_now(ctx: Mapping[str, Any]) -> Result:
    at = ctx.get("at")
    if at is None:
        return Result(Check.VALID_NOW, Outcome.PASS, "historical mode reads every window")
    start, end = ctx.get("window") or (None, None)
    if start is not None and start > at:
        return Result(Check.VALID_NOW, Outcome.BLOCK, f"valid from {start}, after {at}")
    if end is not None and end <= at:
        return Result(Check.VALID_NOW, Outcome.BLOCK, f"valid until {end}, not after {at}")
    return Result(Check.VALID_NOW, Outcome.PASS)


def _not_quarantined(ctx: Mapping[str, Any]) -> Result:
    if ctx.get("quarantined"):
        return Result(Check.NOT_QUARANTINED, Outcome.BLOCK, "quarantined items are never recalled")
    return Result(Check.NOT_QUARANTINED, Outcome.PASS)


def _in_read_scope(ctx: Mapping[str, Any]) -> Result:
    label = ctx.get("label")
    if label not in ctx.get("read_labels", ()):
        return Result(Check.IN_READ_SCOPE, Outcome.BLOCK, f"label {label} is outside the client's read scope")
    return Result(Check.IN_READ_SCOPE, Outcome.PASS)


def _label_defined(ctx: Mapping[str, Any]) -> Result:
    if ctx.get("label_defined") is False:
        return Result(Check.LABEL_DEFINED, Outcome.BLOCK, f"label {ctx.get('label')} is not defined by this deployment")
    return Result(Check.LABEL_DEFINED, Outcome.PASS)


def _not_suppressed(ctx: Mapping[str, Any]) -> Result:
    if ctx.get("record_id") in ctx.get("suppressed", ()):
        return Result(Check.NOT_SUPPRESSED, Outcome.BLOCK, "the user suppressed this item")
    return Result(Check.NOT_SUPPRESSED, Outcome.PASS)


def _not_mastered(ctx: Mapping[str, Any]) -> Result:
    predicate = ctx.get("predicate")
    if predicate is not None and predicate in ctx.get("blocked_predicates", ()):
        return Result(Check.NOT_MASTERED, Outcome.BLOCK, f"{predicate} is mastered by another server")
    return Result(Check.NOT_MASTERED, Outcome.PASS)


def _approval_current(ctx: Mapping[str, Any]) -> Result:
    approval = ctx.get("approval")
    if approval is None or approval == "approved":
        return Result(Check.APPROVAL_CURRENT, Outcome.PASS)
    if approval == "lapsed" and ctx.get("lapse_flagged"):
        return Result(Check.APPROVAL_CURRENT, Outcome.WARN, "edited since the user approved it; returned flagged")
    if approval == "lapsed":
        return Result(Check.APPROVAL_CURRENT, Outcome.BLOCK, "edited since the user approved it")
    return Result(Check.APPROVAL_CURRENT, Outcome.BLOCK, "not approved by the user")


READ_CHECKS: Mapping[Check, CheckFn] = {
    Check.VALID_NOW: _valid_now,
    Check.NOT_QUARANTINED: _not_quarantined,
    Check.IN_READ_SCOPE: _in_read_scope,
    Check.LABEL_DEFINED: _label_defined,
    Check.NOT_SUPPRESSED: _not_suppressed,
    Check.NOT_MASTERED: _not_mastered,
    Check.APPROVAL_CURRENT: _approval_current,
}


def read_engine() -> tuple[RulesEngine, Gate]:
    """The engine and gate every recalled item passes, in every mode. Historical mode passes VALID_NOW by
    leaving `at` unset, so one gate serves all modes."""
    engine = RulesEngine(READ_CHECKS)
    return engine, engine.gate("recall", ["valid_now", "not_quarantined", "label_defined", "in_read_scope", "not_suppressed",
                                          "not_mastered", "approval_current"])


# Write-side checks. Each reads a write context built by core/writes.py for one item:
#   schema_errors: contract-schema problems; secret_kinds: what the scrubber found (never the values);
#   predicate and blocked_predicates: the authority registry; write_mode, may_write and needs: the client's scope
#   and the record kind the item needs; source_kind, user_quote: provenance; pattern_families: instruction
#   patterns that fired; attachments and known_attachments: cited ids and the ids that exist; inbox_quote_found:
#   for a user_inbox item, whether its quote is in a pending inbox note the writer can read; inbox_drafted_only:
#   whether every such note was drafted by a client rather than written by the user; references and
#   reference_domains: the domains an item cites, and the client's domains that store references.

USER_SOURCES = frozenset({"user_stated", "user_inbox"})
FIRST_PARTY_SOURCES = frozenset({"user_stated", "user_inbox", "client_inferred"})


def _schema_valid(ctx: Mapping[str, Any]) -> Result:
    if errors := ctx.get("schema_errors"):
        return Result(Check.SCHEMA_VALID, Outcome.BLOCK, "; ".join(errors))
    return Result(Check.SCHEMA_VALID, Outcome.PASS)


def _no_secret(ctx: Mapping[str, Any]) -> Result:
    if kinds := ctx.get("secret_kinds"):
        return Result(Check.NO_SECRET, Outcome.BLOCK, ", ".join(kinds))
    return Result(Check.NO_SECRET, Outcome.PASS)


def _scope_allows(ctx: Mapping[str, Any]) -> Result:
    if ctx.get("write_mode") == "none":
        return Result(Check.SCOPE_ALLOWS, Outcome.BLOCK, "read-only")
    if ctx.get("needs") not in ctx.get("may_write", ()):
        return Result(Check.SCOPE_ALLOWS, Outcome.BLOCK, f"may not write {ctx.get('needs')}")
    return Result(Check.SCOPE_ALLOWS, Outcome.PASS)


def _has_user_quote(ctx: Mapping[str, Any]) -> Result:
    source = ctx.get("source_kind")
    if source not in FIRST_PARTY_SOURCES:
        return Result(Check.HAS_USER_QUOTE, Outcome.PASS, "third-party content is quarantined, not quoted")
    if not (ctx.get("user_quote") or "").strip():
        return Result(Check.HAS_USER_QUOTE, Outcome.BLOCK, "no verbatim quote from the user")
    return Result(Check.HAS_USER_QUOTE, Outcome.PASS)


def _inbox_quote_found(ctx: Mapping[str, Any]) -> Result:
    """`user_inbox` carries first-party trust, so its quote must be the user's own words from a pending inbox note,
    never the agent's inference."""
    if ctx.get("source_kind") == "user_inbox" and not ctx.get("inbox_quote_found"):
        return Result(Check.INBOX_QUOTE_FOUND, Outcome.BLOCK, "the quote is in no pending inbox note")
    return Result(Check.INBOX_QUOTE_FOUND, Outcome.PASS)


def _user_authored(ctx: Mapping[str, Any]) -> Result:
    """A quote found only in client-drafted inbox notes is not the user's own words: it is held until the user
    settles the note, never stored as their statement."""
    if ctx.get("source_kind") == "user_inbox" and ctx.get("inbox_drafted_only"):
        return Result(Check.USER_AUTHORED, Outcome.WARN, "the quote is only in client-drafted inbox notes")
    return Result(Check.USER_AUTHORED, Outcome.PASS)


def _first_party_source(ctx: Mapping[str, Any]) -> Result:
    if ctx.get("source_kind") not in FIRST_PARTY_SOURCES:
        return Result(Check.FIRST_PARTY_SOURCE, Outcome.BLOCK, f"source {ctx.get('source_kind')} is third-party")
    return Result(Check.FIRST_PARTY_SOURCE, Outcome.PASS)


def _no_instruction_pattern(ctx: Mapping[str, Any]) -> Result:
    families = ctx.get("pattern_families") or ()
    # Words from a client-drafted inbox note are not the user's own, so they are screened like any other source.
    if families and (ctx.get("source_kind") not in USER_SOURCES or ctx.get("inbox_drafted_only")):
        return Result(Check.NO_INSTRUCTION_PATTERN, Outcome.BLOCK, ", ".join(families))
    return Result(Check.NO_INSTRUCTION_PATTERN, Outcome.PASS)


def _attachments_exist(ctx: Mapping[str, Any]) -> Result:
    unknown = [a for a in ctx.get("attachments") or () if a not in ctx.get("known_attachments", ())]
    if unknown:
        return Result(Check.ATTACHMENTS_EXIST, Outcome.BLOCK, ", ".join(unknown))
    return Result(Check.ATTACHMENTS_EXIST, Outcome.PASS)


def _references_allowed(ctx: Mapping[str, Any]) -> Result:
    """A cited reference must name one of the client's domains that stores references, from a scope that may write
    them, so a pointer is never kept for a master the client cannot reach."""
    cited = list(ctx.get("references") or ())
    if not cited:
        return Result(Check.REFERENCES_ALLOWED, Outcome.PASS)
    if "reference" not in ctx.get("may_write", ()):
        return Result(Check.REFERENCES_ALLOWED, Outcome.BLOCK, "scope")
    allowed = set(ctx.get("reference_domains") or ())
    if unknown := sorted({d for d in cited if d not in allowed}):
        return Result(Check.REFERENCES_ALLOWED, Outcome.BLOCK, ", ".join(unknown))
    return Result(Check.REFERENCES_ALLOWED, Outcome.PASS)


WRITE_CHECKS: Mapping[Check, CheckFn] = {
    Check.SCHEMA_VALID: _schema_valid,
    Check.NO_SECRET: _no_secret,
    Check.NOT_MASTERED: _not_mastered,
    Check.SCOPE_ALLOWS: _scope_allows,
    Check.HAS_USER_QUOTE: _has_user_quote,
    Check.INBOX_QUOTE_FOUND: _inbox_quote_found,
    Check.USER_AUTHORED: _user_authored,
    Check.FIRST_PARTY_SOURCE: _first_party_source,
    Check.NO_INSTRUCTION_PATTERN: _no_instruction_pattern,
    Check.ATTACHMENTS_EXIST: _attachments_exist,
    Check.REFERENCES_ALLOWED: _references_allowed,
}


def write_engine() -> tuple[RulesEngine, Gate]:
    """The engine and gate every written item passes. Third-party sources and instruction patterns never refuse:
    they are warnings that routing turns into quarantine. A quote found only in client-drafted inbox notes is a
    warning that routing holds for the note's verdict. A missing quote can be overridden with a reason, which
    routing turns into a claim held for the user's ratification."""
    engine = RulesEngine(WRITE_CHECKS)
    return engine, engine.gate(
        "write", ["schema_valid", "no_secret", "not_mastered", "scope_allows", "has_user_quote", "inbox_quote_found",
                  "user_authored", "first_party_source", "no_instruction_pattern", "attachments_exist",
                  "references_allowed"],
        warn_only=["user_authored", "first_party_source", "no_instruction_pattern"], overridable=["has_user_quote"])


def draft_engine() -> tuple[RulesEngine, Gate]:
    """The gate a drafted inbox note passes: it must fit the contract and the client's scope and hold no secret.
    It needs no quote: it is a candidate the user settles, and the claims recorded from it are gated on their
    own."""
    engine = RulesEngine(WRITE_CHECKS)
    return engine, engine.gate("draft", ["schema_valid", "no_secret", "scope_allows", "references_allowed"])


def episode_engine() -> tuple[RulesEngine, Gate]:
    """The gate an episode passes: a client's summary of a conversation with the user's quotes, so it needs no
    quote check and is never quarantined, but it may hold no secret and must fit the client's scope."""
    engine = RulesEngine(WRITE_CHECKS)
    return engine, engine.gate("episode", ["schema_valid", "no_secret", "scope_allows", "attachments_exist"])


@dataclass(frozen=True)
class Refusal:
    """A refusal written for an agent reader."""

    rule: str
    message: str
    allowed: tuple[str, ...]
    instruction: str = "Tell the user what was refused and why. Do not work around this limit with other tools."

    def to_dict(self) -> dict[str, Any]:
        return {"refused": True, "rule": self.rule, "message": self.message, "allowed": list(self.allowed), "instruction": self.instruction}


def phase_not_enabled(tool: str, phase: int) -> Refusal:
    return Refusal(
        rule="phase_not_enabled",
        message=f"{tool} is not available until Phase {phase} of pv-memory.",
        allowed=("memory_recall", "memory_context", "memory_get"),
    )
