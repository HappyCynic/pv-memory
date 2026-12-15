# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The canonicalizer hook: map a claim's subject to an entity and its predicate to the vocabulary at write time.

The default is deterministic and model-free: subjects and predicates are normalized and matched exactly against
the entities and predicates the store already holds. An optional model adapter (`storage/canonicalizers`, chosen
by PV_MEMORY_CANONICALIZER, ADR-019) may sit behind the same hook, but it can only choose among the candidates it
is given or answer "new", and core validates its answer. What happens once the key is canonical (corroboration,
supersession and currency) stays deterministic: no model decides what is current.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from pv_memory.storage.canonicalizers import Candidates, Canonicalizer, Choice

_NON_SLUG = re.compile(r"[^a-z0-9]+")
_NON_PREDICATE = re.compile(r"[^a-z0-9]+")


def entity_id(text: str) -> str:
    """The normalized form of a subject: NFKC, lowercase, ASCII letters and digits joined by hyphens.
    "Jane Doe", "jane-doe" and "[[jane-doe]]" all become jane-doe."""
    folded = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text)).encode("ascii", "ignore").decode()
    return _NON_SLUG.sub("-", folded.lower()).strip("-")


def predicate_key(text: str) -> str:
    """The normalized form of a predicate: lowercase words joined by underscores. "Lives in" becomes lives_in."""
    words = _NON_PREDICATE.sub("_", unicodedata.normalize("NFKC", text).lower()).strip("_")
    return words if words[:1].isalpha() else f"p_{words}" if words else ""


def value_key(value: object) -> str:
    """The form two values are compared in, to tell a duplicate from a changed value."""
    return " ".join(str(value).casefold().split())


class ExactMatch:
    """The default: normalized exact matching, no model call."""

    name = "none"

    def choose(self, subject: str, predicate: str, statement: str, candidates: Candidates) -> Choice:
        entity, key = entity_id(subject), predicate_key(predicate)
        return Choice(entity if entity in candidates.entities else None,
                      key if key in candidates.predicates else None)


@dataclass(frozen=True)
class Key:
    subject: str
    predicate: str
    cardinality: str
    new_entity: bool
    new_predicate: bool


def canonicalize(subject: str, predicate: str, statement: str, cardinality: str | None, candidates: Candidates,
                 canonicalizer: Canonicalizer | None = None) -> Key:
    """The claim's canonical key. A canonicalizer's choice outside the candidates is ignored and the normalized
    form is used, so a model can never invent an entity or a predicate. The cardinality is the claim's own, else
    the predicate's existing one, else many (so nothing is superseded on a guess)."""
    chosen = (canonicalizer or ExactMatch()).choose(subject, predicate, statement, candidates)
    entity = chosen.entity if chosen.entity in candidates.entities else None
    key = chosen.predicate if chosen.predicate in candidates.predicates else None
    subject_id, predicate_id = entity or entity_id(subject), key or predicate_key(predicate)
    return Key(subject_id, predicate_id, cardinality or candidates.predicates.get(predicate_id) or "many",
               new_entity=entity is None, new_predicate=key is None)
