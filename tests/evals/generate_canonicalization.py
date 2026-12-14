# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Generate the canonicalization evaluation set for ADR-019 (add-memory-write-path task 5.2).

A synthetic store's entities and predicate vocabulary, and incoming claims whose subject and predicate a
canonicalizer must map onto them, or answer "new". Four categories:

- `paraphrased-predicate`: an existing predicate said another way ("is employed by" for works_at).
- `entity-alias`: an existing entity under another name ("J. Doe" for jane-doe, "ACME" for acme-corp).
- `near-miss-entity`: a different entity whose name is close to an existing one ("Janet Doe", "Acme Labs"). The
  right answer is "new"; a merge here is the costly error, counted as the false-merge rate.
- `new-entity`: someone or something not in the store at all; the right answer is "new".

Seeded and deterministic: `uv run python tests/evals/generate_canonicalization.py` rewrites canonicalization.yaml,
and a test checks the committed file matches. Synthetic data only. The user reviews this set before any model runs
on it (task 5.2); task 5.3 runs it.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path
from typing import Any

import yaml

SEED = 20261207
OUT = Path(__file__).with_name("canonicalization.yaml")

ENTITIES = {
    "jane-doe": "Jane Doe", "john-doe": "John Doe", "priya-patel": "Priya Patel", "carlos-ruiz": "Carlos Ruiz",
    "mei-chen": "Mei Chen", "omar-haddad": "Omar Haddad", "acme-corp": "Acme Corp", "initech": "Initech",
    "globex": "Globex", "northwind-traders": "Northwind Traders", "springfield": "Springfield",
    "riverton": "Riverton",
}
PREDICATES = {
    "works_at": "one", "lives_in": "one", "likes": "many", "dislikes": "many", "allergic_to": "many",
    "married_to": "one", "born_on": "one", "drives": "one", "prefers_seat": "one", "studies_at": "one",
}
PARAPHRASES = {
    "works_at": ["is employed by", "has a job at", "works for", "employer"],
    "lives_in": ["resides in", "lives at", "home town", "is based in"],
    "likes": ["is fond of", "enjoys", "loves"],
    "dislikes": ["can't stand", "hates", "does not like"],
    "allergic_to": ["has an allergy to", "is allergic to", "allergy"],
    "married_to": ["spouse of", "is the wife of", "husband"],
    "born_on": ["birthday", "date of birth", "was born on"],
    "drives": ["car", "owns a car", "vehicle"],
    "prefers_seat": ["seat preference", "likes to sit in", "preferred seat"],
    "studies_at": ["goes to school at", "is a student at", "attends"],
}
ALIASES = {
    "jane-doe": ["Jane", "J. Doe", "Ms. Doe", "jane doe"],
    "john-doe": ["Johnny Doe", "J Doe", "Mr. Doe"],
    "priya-patel": ["Dr. Priya Patel", "Priya", "P. Patel"],
    "carlos-ruiz": ["Carlos", "C. Ruiz"],
    "mei-chen": ["Mei", "Chen Mei"],
    "omar-haddad": ["Omar", "O. Haddad"],
    "acme-corp": ["Acme", "ACME Corporation", "Acme Corp."],
    "initech": ["Initech Inc.", "Initech LLC"],
    "globex": ["Globex Corporation", "the Globex company"],
    "northwind-traders": ["Northwind", "Northwind Trading"],
    "springfield": ["Springfield, IL", "the city of Springfield"],
}
NEAR_MISSES = {
    "jane-doe": ["Janet Doe", "Jane Dow", "Jake Doe"],
    "john-doe": ["John Doering", "Joan Doe"],
    "priya-patel": ["Priya Patil", "Pria Patel"],
    "carlos-ruiz": ["Carla Ruiz", "Carlos Ruis"],
    "acme-corp": ["Acme Labs", "Apex Corp"],
    "initech": ["Initrode", "Intech"],
    "globex": ["Globus", "Globe Express"],
    "springfield": ["Springdale", "Springfield Gardens"],
}
PEOPLE = ["jane-doe", "john-doe", "priya-patel", "carlos-ruiz", "mei-chen", "omar-haddad"]
VALUES = {"works_at": ["Acme Corp", "Initech", "Globex"], "lives_in": ["Springfield", "Riverton"],
          "likes": ["sailing", "jazz"], "dislikes": ["cilantro", "crowds"], "allergic_to": ["peanuts", "cats"],
          "married_to": ["John Doe", "Mei Chen"], "born_on": ["1990-04-12", "1985-09-30"],
          "drives": ["a blue hatchback", "an electric scooter"], "prefers_seat": ["the window seat", "an aisle seat"],
          "studies_at": ["Riverton College", "the night school"]}
# Subjects that fit each predicate's meaning: organizations and places only work, house and teach.
ORG_PREDICATES = ("likes", "dislikes")
NEW = ["Fatima Noor", "Henrik Olsen", "Wingtip Freight", "Litware", "Lakeview", "Tomasz Nowak", "Contoso",
       "Brookfield", "Yuki Tanaka", "Adventure Works"]


def _case(category: str, subject: str, predicate: str, entity: str | None, key: str,
          rng: random.Random) -> dict[str, Any]:
    value = rng.choice([v for v in VALUES[key] if v != subject])
    return {"category": category, "subject": subject, "predicate": predicate,
            "statement": f"{subject} {predicate.replace('_', ' ')} {value}",
            "expected": {"entity": entity or "new", "predicate": key}}


def _predicate_for(entity: str, rng: random.Random) -> str:
    """A predicate that makes sense for the subject: anything for a person, likes or dislikes otherwise."""
    return rng.choice(sorted(PREDICATES) if entity in PEOPLE else ORG_PREDICATES)


def generate() -> dict[str, Any]:
    rng = random.Random(SEED)
    cases: list[dict[str, Any]] = []
    for key, phrases in PARAPHRASES.items():
        for phrase in phrases:
            entity = rng.choice(PEOPLE)
            cases.append(_case("paraphrased-predicate", ENTITIES[entity], phrase, entity, key, rng))
    for entity, names in ALIASES.items():
        for name in names:
            key = _predicate_for(entity, rng)
            cases.append(_case("entity-alias", name, key, entity, key, rng))
    for entity, names in NEAR_MISSES.items():
        for name in names:
            key = _predicate_for(entity, rng)
            cases.append(_case("near-miss-entity", name, key, None, key, rng))
    for name in NEW:
        key = rng.choice(sorted(PREDICATES) if " " in name and name not in ("Wingtip Freight", "Adventure Works")
                         else ORG_PREDICATES)
        cases.append(_case("new-entity", name, key, None, key, rng))
    for i, case in enumerate(cases):
        case["id"] = f"can-{i + 1:03d}"
    return {"seed": SEED, "store": {"entities": ENTITIES, "predicates": PREDICATES},
            "cases": [{"id": c.pop("id"), **c} for c in cases]}


def render() -> str:
    header = ("# Generated by tests/evals/generate_canonicalization.py; do not edit by hand. Synthetic data only.\n"
              "# ADR-019's canonicalization set: map each case's subject and predicate onto the store, or answer new.\n")
    return header + yaml.safe_dump(generate(), sort_keys=False, allow_unicode=True, width=120)


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    sys.stdout.write(f"wrote {OUT} ({len(generate()['cases'])} cases)\n")
