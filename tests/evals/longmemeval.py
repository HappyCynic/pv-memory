# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Cross-check embedders on LongMemEval (add-recall-and-authority task 10, step c).

LongMemEval (Wu et al., MIT licence) is downloaded by the user or the runner, never committed:
https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned (longmemeval_s_cleaned.json, about 280 MB).

    uv sync --extra fastembed
    uv run python tests/evals/longmemeval.py --data <dir>/longmemeval_s_cleaned.json --embedder fastembed \\
        --model BAAI/bge-small-en-v1.5 > out.json

Each haystack session becomes one semantic record (its user and assistant turns, dated by the session) and goes
through the real indexing path, so the scrubber and required fields apply. Per question, a fresh index holds only
that question's haystack. Two measurements:

- Retrieval: sessions ranked by vector similarity alone and by full-text search alone; recall@5 is whether any
  (and whether all) evidence sessions are in the top 5. Comparable in kind to published LongMemEval recall@5.
- Pipeline: pv-memory's recall at each answer threshold; evidence in the returned top 5 for answerable questions,
  and abstention on the `_abs` questions. Answer correctness needs a judge model, so it is not scored.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from typing import Any

from pv_memory.core import indexing, recall, records, text
from pv_memory.core.recall import Memory
from pv_memory.storage.backends import open_store
from pv_memory.storage.embedders import open_embedder
from pv_memory.storage.index import Index
from pv_memory.storage.journal import Journal

STORE = "mem-core"
THRESHOLDS = [0.0, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8]
DOC_BATCH = 64


def when(value: str) -> datetime:
    """LongMemEval's '2023/05/30 (Tue) 23:40' as an aware datetime (UTC; the dataset gives no zone)."""
    day, _, rest = value.partition(" (")
    return datetime.strptime(day + rest.partition(")")[2], "%Y/%m/%d %H:%M").replace(tzinfo=UTC)


def session_text(turns: list[dict[str, str]]) -> str:
    return "\n".join(f"{t['role']}: {t['content']}" for t in turns)


def record_for(session_id: str, body: str, dated: datetime) -> dict[str, Any]:
    digest = hashlib.sha256(f"{session_id}\0{body}".encode()).hexdigest()[:16].upper()
    return {"id": f"clm-{digest}", "type": "semantic", "subject": "user", "predicate": "discussed",
            "cardinality": "many", "value": session_id, "statement": body, "attribution": "user-stated",
            "trust": "first-party", "sensitivity": "general", "valid_from": dated.date().isoformat(),
            "recorded_at": dated.isoformat()}


class Precomputed:
    """Serves document vectors computed once for every unique session; embeds questions live."""

    def __init__(self, inner: Any, documents: dict[str, list[float]]):
        self.inner, self.name, self.dim, self.documents = inner, inner.name, inner.dim, documents

    def embed_documents(self, texts: Any) -> list[list[float]]:
        return [self.documents[t] for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self.inner.embed_query(query)


def recall_at_5(ranked: list[str], evidence: set[str]) -> tuple[bool, bool]:
    top = set(ranked[:5])
    return bool(top & evidence), evidence <= top


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--core", default="vault-templates/mem-core")
    parser.add_argument("--embedder", default="none")
    parser.add_argument("--model", default=None)
    parser.add_argument("--semantic-tau", type=float, default=-99.0)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    with open(args.data, encoding="utf-8") as f:
        questions = json.load(f)[: args.limit]
    store = open_store(None, args.core)
    configs = {name: store.read_config(name) for name in records.CONFIG_NAMES}
    policies = configs["policies"]
    policies["types"]["semantic"] = {**policies["types"]["semantic"], "tau": args.semantic_tau}
    # Sessions run to thousands of tokens; lift the budget so it never decides which sessions are returned.
    policies["recall"] = {**policies["recall"], "budget_tokens": 10**9}

    sessions: dict[str, tuple[str, str, datetime]] = {}  # record id -> (session id, text, date)
    for q in questions:
        for sid, turns, dated in zip(q["haystack_session_ids"], q["haystack_sessions"], q["haystack_dates"],
                                     strict=True):
            body = session_text(turns)
            sessions.setdefault(record_for(sid, body, when(dated))["id"], (sid, body, when(dated)))

    inner = open_embedder(args.embedder, args.model)
    embedder = None
    started = time.perf_counter()
    if inner is not None:
        # Embed exactly the text the index will embed for each record.
        bodies = sorted({item.text for rid, (sid, body, dated) in sessions.items()
                         if (item := indexing.index_item(record_for(sid, body, dated), rid[4:])) is not None})
        vectors: dict[str, list[float]] = {}
        for start in range(0, len(bodies), DOC_BATCH):
            batch = bodies[start:start + DOC_BATCH]
            vectors.update(zip(batch, inner.embed_documents(batch), strict=True))
        embedder = Precomputed(inner, vectors)
    embed_seconds = time.perf_counter() - started

    retrieval = {"vector": [], "fulltext": []}
    pipeline: dict[str, list[dict[str, Any]]] = {str(t): [] for t in THRESHOLDS}
    skipped: dict[str, int] = {}
    for q in questions:
        index = Index(embedder=embedder)
        for name, config in configs.items():
            index.put_config(STORE, name, dict(config))
        ids: dict[str, str] = {}
        for sid, turns, dated in zip(q["haystack_session_ids"], q["haystack_sessions"], q["haystack_dates"],
                                     strict=True):
            record = record_for(sid, session_text(turns), when(dated))
            if miss := indexing.index_record(index, STORE, record, record["id"][4:], "rebuild"):
                skipped[miss.rule] = skipped.get(miss.rule, 0) + 1
                continue
            ids[record["id"]] = sid
        evidence = set(q["answer_session_ids"]) & set(ids.values())
        abstain = q["question_id"].endswith("_abs")
        if not abstain and evidence:
            ranked = [ids[i] for i, _ in index.nearest_scored(STORE, q["question"], 50) if i in ids]
            if embedder is not None:
                retrieval["vector"].append(recall_at_5(ranked, evidence))
            fts = text.fts_query(q["question"])
            ranked = [ids[i] for i in index.match(STORE, fts, 50) if i in ids] if fts else []
            retrieval["fulltext"].append(recall_at_5(ranked, evidence))
        memory = Memory(index, Journal(), store=STORE)
        for threshold in THRESHOLDS:
            policies["recall"]["answer_threshold"] = threshold
            index.put_config(STORE, "policies", policies)
            result = recall.recall(memory, q["question"], client="claude", now=when(q["question_date"]))
            returned = [ids[item["id"]] for item in result.items if item["id"] in ids]
            pipeline[str(threshold)].append({"type": q["question_type"], "abs": abstain,
                                             "abstained": result.abstained,
                                             "hit": bool(set(returned[:5]) & evidence) if evidence else None})
        index.close()

    def rate(values: list[bool]) -> float | None:
        return round(sum(values) / len(values), 3) if values else None

    summary: dict[str, Any] = {
        "embedder": args.embedder, "model": args.model, "semantic_tau": args.semantic_tau,
        "questions": len(questions), "sessions": len(sessions), "skipped": skipped,
        "embed_seconds": round(embed_seconds, 1),
        "retrieval": {k: {"questions": len(v), "recall_any_at_5": rate([a for a, _ in v]),
                          "recall_all_at_5": rate([b for _, b in v])} for k, v in retrieval.items() if v},
        "pipeline": {},
    }
    for threshold, rows in pipeline.items():
        answerable = [r for r in rows if not r["abs"] and r["hit"] is not None]
        by_type: dict[str, list[bool]] = {}
        for r in answerable:
            by_type.setdefault(r["type"], []).append(r["hit"])
        summary["pipeline"][threshold] = {
            "evidence_in_top_5": rate([r["hit"] for r in answerable]),
            "answered": rate([not r["abstained"] for r in answerable]),
            "abstention_recall": rate([r["abstained"] for r in rows if r["abs"]]),
            "by_type": {k: rate(v) for k, v in sorted(by_type.items())}}
    json.dump(summary, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
