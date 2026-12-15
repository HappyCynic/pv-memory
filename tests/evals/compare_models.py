# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Run a probe set under one embedder across a sweep of answer thresholds (add-recall-and-authority task 10).

    uv sync --extra fastembed
    uv run python tests/evals/compare_models.py --embedder fastembed --model BAAI/bge-small-en-v1.5 > out.json

Everything but the embedder and the threshold is held fixed: the seeds, the core store's configs and the run time.
Threshold 0 passes every candidate, so its recall@5 is the retrieval view. `--semantic-tau` overrides the semantic
forgetting threshold, to separate the embedder's effect from decay on seeds that have no usage history. Prints one JSON document with
per-family and per-tag scores at each threshold, and cost figures for the embedder. Run each model in its own
process so peak memory is its own.
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from functools import lru_cache
from typing import Any

from pv_memory.core import probes, records
from pv_memory.storage import system
from pv_memory.storage.backends import open_store
from pv_memory.storage.embedders import open_embedder

THRESHOLDS = [0.0, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9]


class CachedQueries:
    """Wraps an embedder so each question is embedded once across the sweep; timing covers the first call."""

    def __init__(self, inner: Any):
        self.inner, self.name, self.dim = inner, inner.name, inner.dim
        self.query_seconds: list[float] = []
        self._query = lru_cache(maxsize=None)(self._embed_query)

    def _embed_query(self, text: str) -> tuple[float, ...]:
        start = time.perf_counter()
        vector = tuple(self.inner.embed_query(text))
        self.query_seconds.append(time.perf_counter() - start)
        return vector

    def embed_documents(self, texts: Any) -> list[list[float]]:
        return self.inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return list(self._query(text))


def scores(report: probes.Report) -> dict[str, Any]:
    def one(s: probes.FamilyScore) -> dict[str, Any]:
        return {"probes": s.probes, "correct": s.correctness, "recall_at_5": s.recall_at_5}

    return {"families": {k: one(v) for k, v in report.families.items()},
            "tags": {k: one(v) for k, v in report.tags.items()},
            "abstention_recall": report.abstention_recall, "authority_compliance": report.authority_compliance,
            "stale_answer_rate": report.stale_answer_rate,
            "failed": [o.probe for o in report.outcomes if not o.correct]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--probes", default="tests/evals/household.yaml")
    parser.add_argument("--core", default="vault-templates/mem-core")
    parser.add_argument("--embedder", default="none")
    parser.add_argument("--model", default=None)
    parser.add_argument("--semantic-tau", type=float, default=None)
    args = parser.parse_args()

    probe_set = system.read_probes(args.probes)
    store = open_store(None, args.core)
    configs = {name: store.read_config(name) for name in records.CONFIG_NAMES}
    if args.semantic_tau is not None:
        types = configs["policies"]["types"]
        types["semantic"] = {**types["semantic"], "tau": args.semantic_tau}
    start = time.perf_counter()
    inner = open_embedder(args.embedder, args.model)
    load_seconds = time.perf_counter() - start
    embedder = CachedQueries(inner) if inner is not None else None
    start = time.perf_counter()
    memory = probes.seeded(probe_set, configs, embedder=embedder)
    index_seconds = time.perf_counter() - start

    policies = dict(configs.get("policies") or {})
    sweep = {}
    for threshold in THRESHOLDS:
        policies["recall"] = {**(policies.get("recall") or {}), "answer_threshold": threshold}
        memory.index.put_config(memory.store, "policies", policies)
        sweep[str(threshold)] = scores(probes.run(memory, probe_set, probes.run_at(probe_set)))

    queries = embedder.query_seconds if embedder else []
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    json.dump({"embedder": args.embedder, "semantic_tau": args.semantic_tau, "model": getattr(inner, "model", None), "dim": getattr(inner, "dim", None),
               "claims": len(probe_set.get("seed_claims") or []), "probes": len(probe_set.get("probes") or []),
               "cost": {"load_seconds": round(load_seconds, 2), "index_seconds": round(index_seconds, 2),
                        "query_ms_mean": round(1000 * sum(queries) / len(queries), 1) if queries else None,
                        "peak_rss_mb": round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024))},
               "sweep": sweep}, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
