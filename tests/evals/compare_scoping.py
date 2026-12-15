# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Run a probe set scoped and unscoped under one embedder at one answer threshold (add-recall-and-authority task 13).

    uv sync --extra fastembed
    uv run python tests/evals/compare_scoping.py --embedder fastembed --model BAAI/bge-small-en-v1.5 > out.json

ADR-016 asks whether narrowing candidates to the question's entity before search beats unscoped hybrid search.
Recall itself is not changed: the index is wrapped so that full-text and vector search see only records about the
entities the question names, and everything after candidate generation (filters, scoring, threshold, budget) runs
as designed. Three variants, everything else held fixed:

- unscoped: recall as designed.
- scoped: candidates are records whose subject the question names; a question naming no known subject falls back
  to unscoped.
- scoped-strict: as scoped, but a question naming no known subject gets no candidates, so recall abstains.

A subject is named when one of its slug's name tokens (`jane-doe` gives `jane` and `doe`) is a word of the question;
when several subjects match, those matching the most tokens are kept, so "Jane Doe" scopes to Jane alone and "Doe"
to every Doe. No model call decides the scope. The probe set's records carry no `domain`, so domain scoping is not
measured here. Prints one JSON document with per-family and per-tag scores for each variant, the probes whose
outcome differs between variants, and how each question was scoped.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable
from typing import Any

from compare_models import CachedQueries, scores

from pv_memory.core import probes, records, text
from pv_memory.storage import system
from pv_memory.storage.backends import open_store
from pv_memory.storage.embedders import open_embedder
from pv_memory.storage.index import Index

VARIANTS = ("unscoped", "scoped", "scoped-strict")
_FTS_TERM = re.compile(r'"([^"]+)"')


class Scoped:
    """An index whose full-text and vector search return only records about the subjects a question names.

    Both searches run over every record and are then cut to the scope, which for an exact search is the same as
    searching the scope alone."""

    def __init__(self, inner: Index, store: str, *, strict: bool):
        self.inner, self.strict = inner, strict
        self.subjects: dict[str, set[str]] = {}
        for row in inner.rows(store):
            if subject := row.item.record.get("subject"):
                self.subjects.setdefault(str(subject), set()).add(row.item.record_id)
        self.names = {s: set(s.split("-")) for s in self.subjects}
        self.total = max(len(inner.rows(store)), 1)
        self.log: dict[str, list[str] | None] = {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def scope(self, query_tokens: Iterable[str]) -> list[str] | None:
        """The subjects a question names, or None when it names none."""
        tokens = set(query_tokens)
        overlap = {s: len(names & tokens) for s, names in self.names.items()}
        best = max(overlap.values(), default=0)
        return sorted(s for s, n in overlap.items() if n == best) if best else None

    def _allowed(self, subjects: list[str] | None) -> set[str] | None:
        if subjects is None:
            return set() if self.strict else None
        return set().union(*(self.subjects[s] for s in subjects))

    def match(self, store: str, query: str, limit: int = 10) -> list[str]:
        allowed = self._allowed(self.scope(t.lower() for t in _FTS_TERM.findall(query)))
        if allowed is None:
            return self.inner.match(store, query, limit)
        return [i for i in self.inner.match(store, query, self.total) if i in allowed][:limit]

    def nearest_scored(self, store: str, query: str, limit: int = 10) -> list[tuple[str, float]]:
        subjects = self.scope(text._tokens(query))
        self.log[query] = subjects
        allowed = self._allowed(subjects)
        if allowed is None:
            return self.inner.nearest_scored(store, query, limit)
        return [(i, s) for i, s in self.inner.nearest_scored(store, query, self.total) if i in allowed][:limit]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--probes", default="tests/evals/household.yaml")
    parser.add_argument("--core", default="vault-templates/mem-core")
    parser.add_argument("--embedder", default="none")
    parser.add_argument("--model", default=None)
    parser.add_argument("--threshold", type=float, default=None, help="default: the core store's policies")
    args = parser.parse_args()

    probe_set = system.read_probes(args.probes)
    configs = {name: open_store(None, args.core).read_config(name) for name in records.CONFIG_NAMES}
    if args.threshold is not None:
        policies = configs["policies"]
        policies["recall"] = {**(policies.get("recall") or {}), "answer_threshold": args.threshold}
    inner = open_embedder(args.embedder, args.model)
    memory = probes.seeded(probe_set, configs, embedder=CachedQueries(inner) if inner is not None else None)
    plain, at = memory.index, probes.run_at(probe_set)

    results: dict[str, dict[str, Any]] = {}
    outcomes: dict[str, dict[str, probes.Outcome]] = {}
    scoped_log: dict[str, list[str] | None] = {}
    for variant in VARIANTS:
        memory.index = plain if variant == "unscoped" else Scoped(plain, memory.store,  # type: ignore[assignment]
                                                                   strict=variant == "scoped-strict")
        report = probes.run(memory, probe_set, at)
        results[variant] = scores(report)
        outcomes[variant] = {o.probe: o for o in report.outcomes}
        if isinstance(memory.index, Scoped):
            scoped_log = memory.index.log

    queries = {str(p["id"]): str(p["query"]) for p in probe_set.get("probes") or []}
    differ = [{"probe": pid, "query": queries[pid], "family": base.family, "tags": list(base.tags),
               "scope": scoped_log.get(queries[pid], "not searched"),
               **{v: outcomes[v][pid].correct for v in VARIANTS},
               "detail": {v: outcomes[v][pid].detail for v in VARIANTS if outcomes[v][pid].detail}}
              for pid, base in outcomes["unscoped"].items()
              if len({outcomes[v][pid].correct for v in VARIANTS}) > 1
              or len({outcomes[v][pid].retrieved for v in VARIANTS}) > 1]
    unscoped_questions = sorted({q for q, s in scoped_log.items() if s is None})
    json.dump({"embedder": args.embedder, "model": getattr(inner, "model", None),
               "answer_threshold": memory.settings()["answer_threshold"], "probes": len(queries),
               "questions_naming_no_subject": unscoped_questions, "variants": results, "differ": differ},
              sys.stdout, indent=1)


if __name__ == "__main__":
    main()
