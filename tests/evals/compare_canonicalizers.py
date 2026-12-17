# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Compare canonicalizers on the ADR-019 set (add-memory-write-path task 5.3).

Runs tests/evals/canonicalization.yaml through core's canonicalizer hook with each candidate behind it: the
deterministic default (no model), embedding similarity, a cross-encoder and fuzzy string matching. Every answer goes
through `core.canonical.canonicalize`, which ignores a choice outside the candidates, exactly as the write path does.

Reports, per candidate and threshold: accuracy per category (subject and predicate both right), the false-merge rate
on near-miss entities (a different entity mapped onto an existing one), and the time per claim.

    uv sync --extra fastembed --extra fuzzy
    uv run python tests/evals/compare_canonicalizers.py [--out path.md]

Model weights download once from Hugging Face into PV_MEMORY_EMBED_CACHE; no claim text leaves the host.
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

from pv_memory.core import canonical
from pv_memory.storage.canonicalizers import Candidates, Canonicalizer

SET = Path(__file__).with_name("canonicalization.yaml")
CATEGORIES = ("paraphrased-predicate", "entity-alias", "near-miss-entity", "new-entity")


def load() -> tuple[Candidates, list[dict[str, Any]]]:
    data = yaml.safe_load(SET.read_text(encoding="utf-8"))
    store = data["store"]
    return Candidates(frozenset(store["entities"]), dict(store["predicates"])), data["cases"]


def run(name: str, chooser: Canonicalizer | None, candidates: Candidates, cases: list[dict[str, Any]]) -> dict[str, Any]:
    right: dict[str, int] = defaultdict(int)
    total: dict[str, int] = defaultdict(int)
    entity_right = predicate_right = merges = near = 0
    misses: list[str] = []
    start = time.perf_counter()
    for case in cases:
        key = canonical.canonicalize(case["subject"], case["predicate"], case["statement"], None, candidates, chooser)
        # The model's choice: a merge it would have made is now a proposal for the user (ADR-019, #45).
        entity = key.proposed or ("new" if key.new_entity else key.subject)
        predicate = "new" if key.new_predicate else key.predicate
        expected = case["expected"]
        ok_entity, ok_predicate = entity == expected["entity"], predicate == expected["predicate"]
        entity_right += ok_entity
        predicate_right += ok_predicate
        total[case["category"]] += 1
        right[case["category"]] += ok_entity and ok_predicate
        if case["category"] == "near-miss-entity":
            near += 1
            merges += entity != "new"
        if not (ok_entity and ok_predicate):
            misses.append(f"{case['id']} {case['subject']!r} / {case['predicate']!r} -> {entity} / {predicate}")
    elapsed = time.perf_counter() - start
    return {"name": name, "per_category": {c: (right[c], total[c]) for c in CATEGORIES},
            "overall": (sum(right.values()), len(cases)), "entity": (entity_right, len(cases)),
            "predicate": (predicate_right, len(cases)), "false_merges": (merges, near),
            "ms_per_claim": 1000 * elapsed / len(cases), "misses": misses}


def pct(pair: tuple[int, int]) -> str:
    right, total = pair
    return f"{100 * right / total:.0f}% ({right}/{total})" if total else "n/a"


def candidates_to_run() -> list[tuple[str, Any]]:
    """(label, a factory returning the canonicalizer) for every candidate and threshold measured."""
    from pv_memory.storage.canonicalizers.cross_encoder import CrossEncoderCanonicalizer
    from pv_memory.storage.canonicalizers.embedding import EmbeddingCanonicalizer
    from pv_memory.storage.canonicalizers.fuzzy import FuzzyCanonicalizer
    from pv_memory.storage.embedders import open_embedder

    embedder = open_embedder("fastembed", "BAAI/bge-small-en-v1.5")
    cross = CrossEncoderCanonicalizer("Xenova/ms-marco-MiniLM-L-6-v2")
    out: list[tuple[str, Any]] = [("default (exact, no model)", None)]
    for t in (0.80, 0.85, 0.90):
        out.append((f"embedding bge-small, threshold {t:.2f}", EmbeddingCanonicalizer(embedder, threshold=t)))
    for t in (0.3, 0.5, 0.7, 0.9):
        cross_t = CrossEncoderCanonicalizer.__new__(CrossEncoderCanonicalizer)
        cross_t.runtime, cross_t.threshold, cross_t.name = cross.runtime, t, cross.name
        out.append((f"cross-encoder MiniLM-L6, threshold {t:.1f}", cross_t))
    for t in (80.0, 85.0, 90.0, 95.0):
        out.append((f"fuzzy WRatio, threshold {t:.0f}", FuzzyCanonicalizer(threshold=t)))
    return out


def report(results: list[dict[str, Any]], cases: int) -> str:
    header = ("| Candidate | Paraphrased predicate | Entity alias | Near-miss entity | New entity | Overall | "
              "False merges (near-miss) | ms per claim |")
    lines = [header, "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in results:
        cats = [pct(r["per_category"][c]) for c in CATEGORIES]
        lines.append(f"| {r['name']} | {' | '.join(cats)} | {pct(r['overall'])} | {pct(r['false_merges'])} | "
                     f"{r['ms_per_claim']:.1f} |")
    return "\n".join(lines) + f"\n\n{cases} cases.\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=None, help="write the table and misses as Markdown")
    args = parser.parse_args(argv)
    candidates, cases = load()
    results = [run(label, chooser, candidates, cases) for label, chooser in candidates_to_run()]
    table = report(results, len(cases))
    sys.stdout.write(table)
    if args.out:
        misses = "\n".join(f"\n### {r['name']}\n\n" + "\n".join(f"- {m}" for m in r["misses"]) for r in results)
        args.out.write_text(table + "\n## Misses\n" + misses + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
