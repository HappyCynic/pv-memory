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
    Check.NOT_SUPPRESSED: _not_suppressed,
    Check.NOT_MASTERED: _not_mastered,
    Check.APPROVAL_CURRENT: _approval_current,
}


def read_engine() -> tuple[RulesEngine, Gate]:
    """The engine and gate every recalled item passes, in every mode. Historical mode passes VALID_NOW by
    leaving `at` unset, so one gate serves all modes."""
    engine = RulesEngine(READ_CHECKS)
    return engine, engine.gate("recall", ["valid_now", "not_quarantined", "in_read_scope", "not_suppressed",
                                          "not_mastered", "approval_current"])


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
