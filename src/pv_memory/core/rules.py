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
