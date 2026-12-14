# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Sensitivity labels as deployment data (add-onboarding): the `labels` block of the scopes config.

Each label has a name and a description the onboarding conversation shows the user; `default_label` is the label an
unlabelled record reads as. The block is optional: without it the six built-in labels below apply, so stores made
before labels became data need no edit. A record whose label the list does not define is unusable (core leaves it
out and `vault-check` reports `label_undefined`); a client's `read_labels` or the default naming an undefined label
makes the scopes config invalid.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

BUILT_IN: Mapping[str, str] = {
    "general": "Fine for any connected assistant to see: preferences, general facts, public information.",
    "personal": "About you and your life, for assistants you trust with personal context.",
    "family": "About your family and household members.",
    "health": "Health, medical and wellbeing information.",
    "finance": "Money, accounts and financial details.",
    "work": "Your job, employer, colleagues and work projects.",
}
BUILT_IN_DEFAULT = "personal"


@dataclass(frozen=True)
class Labels:
    descriptions: Mapping[str, str]
    default: str

    @property
    def names(self) -> frozenset[str]:
        return frozenset(self.descriptions)

    def defines(self, label: str) -> bool:
        return label in self.descriptions

    def of(self, record: Mapping[str, Any]) -> str:
        """A record's label: its own, else the default. The result may be undefined; check with `defines`."""
        value = record.get("sensitivity")
        return value if isinstance(value, str) and value else self.default


def from_scopes(scopes: Mapping[str, Any] | None) -> Labels:
    """The deployment's labels from the scopes config, or the built-in six when it defines none."""
    scopes = scopes or {}
    defined = scopes.get("labels")
    descriptions = dict(defined) if isinstance(defined, Mapping) and defined else dict(BUILT_IN)
    return Labels(descriptions, str(scopes.get("default_label") or BUILT_IN_DEFAULT))


def client_default(scopes: Mapping[str, Any] | None, client: str) -> str:
    """The label a client's unlabelled writes take: its own `default_label`, else the deployment's default."""
    scope = ((scopes or {}).get("clients") or {}).get(client) or {}
    return str(scope.get("default_label") or from_scopes(scopes).default)


def problems(scopes: Mapping[str, Any]) -> list[tuple[str, str]]:
    """(path, message) for each label the scopes config uses but does not define: in a client's `read_labels`, as
    a client's `default_label`, or as the deployment's default; and for a client default the client cannot read."""
    labels = from_scopes(scopes)
    out = []
    if not labels.defines(labels.default):
        out.append(("default_label", f"{labels.default!r} is not a label in `labels`"))
    for client, scope in sorted((scopes.get("clients") or {}).items()):
        for label in scope.get("read_labels") or ():
            if not labels.defines(label):
                out.append((f"clients/{client}/read_labels", f"{label!r} is not a label in `labels`"))
        own = scope.get("default_label")
        if own is not None and not labels.defines(own):
            out.append((f"clients/{client}/default_label", f"{own!r} is not a label in `labels`"))
        elif own is not None and own not in (scope.get("read_labels") or ()):
            out.append((f"clients/{client}/default_label", (f"{own!r} is not in this client's read_labels, so it "
                        "could not read what it writes without a label")))
    return out
