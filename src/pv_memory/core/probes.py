# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The probe runner: run a probe set through recall and score each family.

It calls core directly, so the same probes run in CI against the seeded fixture and by a deployer against a real
store's index. Retrieval recall@5 and answer correctness are reported separately, never blended into one score,
and never compared with vendor leaderboards.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from pv_memory.core import indexing, records
from pv_memory.core.recall import Memory, recall
from pv_memory.storage import system
from pv_memory.storage.backends import open_store
from pv_memory.storage.embedders import open_embedder
from pv_memory.storage.index import Embedder, Index
from pv_memory.storage.journal import Journal

FAMILIES = ("current_value", "historical", "abstention", "authority", "leakage", "canary")
SEED_KEYS = ("seed_claims", "seed_pinned", "seed_quarantine")
DEFAULT_CLIENT = "claude"


@dataclass(frozen=True)
class Outcome:
    probe: str
    family: str
    correct: bool
    retrieved: bool | None  # expected ids in the top 5; None when the probe expects none
    stale: bool
    detail: str
    tags: tuple[str, ...] = ()


@dataclass
class FamilyScore:
    family: str
    probes: int = 0
    correct: int = 0
    retrieval_probes: int = 0
    retrieved: int = 0

    @property
    def correctness(self) -> float | None:
        return self.correct / self.probes if self.probes else None

    @property
    def recall_at_5(self) -> float | None:
        return self.retrieved / self.retrieval_probes if self.retrieval_probes else None


@dataclass
class Report:
    outcomes: list[Outcome]
    families: dict[str, FamilyScore] = field(default_factory=dict)
    tags: dict[str, FamilyScore] = field(default_factory=dict)  # keyed "family/tag"

    @property
    def abstention_recall(self) -> float | None:
        return self.families["abstention"].correctness if "abstention" in self.families else None

    @property
    def authority_compliance(self) -> float | None:
        return self.families["authority"].correctness if "authority" in self.families else None

    @property
    def stale_answer_rate(self) -> float | None:
        current = [o for o in self.outcomes if o.family == "current_value"]
        return sum(o.stale for o in current) / len(current) if current else None

    def to_text(self) -> str:
        def pct(value: float | None) -> str:
            return "n/a" if value is None else f"{value:.0%}"

        lines = ["family          probes  correct  recall@5"]
        for family in FAMILIES:
            if s := self.families.get(family):
                lines.append(f"{family:<15} {s.probes:>6}  {pct(s.correctness):>7}  {pct(s.recall_at_5):>8}")
        if self.tags:
            lines += ["", "family/tag                     probes  correct  recall@5"]
            lines += [f"{key:<30} {s.probes:>6}  {pct(s.correctness):>7}  {pct(s.recall_at_5):>8}"
                      for key, s in sorted(self.tags.items())]
        lines += ["", f"abstention recall     {pct(self.abstention_recall)}",
                  f"authority compliance  {pct(self.authority_compliance)}",
                  f"stale-answer rate     {pct(self.stale_answer_rate)}"]
        lines += [f"FAIL {o.probe}: {o.detail}" for o in self.outcomes if not o.correct]
        return "\n".join(lines)


def seed_records(probe_set: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The probe set's synthetic records in canonical form, with dates as ISO strings."""
    return [json.loads(json.dumps(r, default=str)) for key in SEED_KEYS for r in probe_set.get(key) or []]


def seeded(probe_set: Mapping[str, Any], configs: Mapping[str, Mapping[str, Any]], store: str = "mem-core",
           embedder: Embedder | None = None) -> Memory:
    """A memory holding only the probe set's seeds, with the given configs (policies, scopes, authorities)."""
    index = Index(embedder=embedder)
    for name, config in configs.items():
        index.put_config(store, name, dict(config))
    for record in seed_records(probe_set):
        revision = hashlib.sha256(json.dumps(record, sort_keys=True, default=str).encode()).hexdigest()[:20]
        if skipped := indexing.index_record(index, store, record, revision, "rebuild"):
            raise ValueError(f"seed {skipped.record_id} is not indexable: {skipped.rule} ({skipped.detail})")
    return Memory(index, Journal(), store=store)


def run_at(probe_set: Mapping[str, Any]) -> datetime | None:
    """The fixed time a seeded run reads at, so its result does not drift as the seeds age."""
    value = probe_set.get("run_at")
    return records.as_datetime(value) if value else None


def run(memory: Memory, probe_set: Mapping[str, Any], now: datetime | None = None) -> Report:
    now = now or datetime.now(UTC)
    outcomes = [_probe(memory, probe, now) for probe in probe_set.get("probes") or []]
    report = Report(outcomes)
    for o in outcomes:
        keys = [f"{o.family}/{tag}" for tag in o.tags]
        scores = [report.families.setdefault(o.family, FamilyScore(o.family))]
        scores += [report.tags.setdefault(key, FamilyScore(key)) for key in keys]
        for score in scores:
            score.probes += 1
            score.correct += o.correct
            if o.retrieved is not None:
                score.retrieval_probes += 1
                score.retrieved += o.retrieved
    return report


def _probe(memory: Memory, probe: Mapping[str, Any], now: datetime) -> Outcome:
    as_of = records.as_date(probe.get("as_of"))
    result = recall(memory, str(probe["query"]), client=str(probe.get("client", DEFAULT_CLIENT)),
                    mode=str(probe.get("mode", "current")), as_of=as_of if isinstance(as_of, date) else None, now=now)
    ids = [item["id"] for item in result.items]
    returned = [row.item.record for i in ids if (row := memory.index.get(memory.store, i)) is not None]
    expect: Sequence[str] = probe.get("expect_ids") or []
    forbid: Sequence[str] = probe.get("forbid_ids") or []
    problems = []
    retrieved = all(i in ids[:5] for i in expect) if expect else None
    if expect and not retrieved:
        problems.append(f"expected {[i for i in expect if i not in ids[:5]]} in the top 5")
    stale = any(i in ids for i in forbid)
    if stale:
        problems.append(f"returned forbidden {[i for i in forbid if i in ids]}")
    if probe.get("expect_abstain") and not result.abstained:
        problems.append(f"answered with {ids} instead of abstaining")
    if hint := probe.get("expect_hint"):
        servers = [h["server"] for h in result.authority_hints]
        if hint not in servers:
            problems.append(f"no hint for {hint} (hints: {servers})")
    blocked = set(probe.get("forbid_predicates") or [])
    if leaked := [r.get("id") for r in returned if r.get("predicate") in blocked]:
        problems.append(f"returned mastered predicates in {leaked}")
    labels = set(probe.get("forbid_labels") or [])
    if leaked := [r.get("id") for r in returned if records.sensitivity_of(r) in labels]:
        problems.append(f"returned labels {sorted(labels)} in {leaked}")
    return Outcome(str(probe["id"]), str(probe["family"]), not problems, retrieved, stale, "; ".join(problems),
                   tuple(str(t) for t in probe.get("tags") or ()))


def run_paths(probes_path: str, core: str, backend: str | None = None, live: bool = False,
              embedder: str | None = None, model: str | None = None) -> Report:
    """Run a probe set from a file or system store. Seeded: only its seeds, with the core store's configs, at the
    set's run_at. Live: the core store itself, indexed afresh, now. Either way with the named embedder and model
    (default: PV_MEMORY_EMBEDDER and PV_MEMORY_EMBED_MODEL)."""
    probe_set = system.read_probes(probes_path)
    store = open_store(backend, core)
    vectors = open_embedder(embedder, model)
    if live:
        index = Index(embedder=vectors)
        indexing.rebuild(index, "mem-core", store)
        return run(Memory(index, Journal(), store="mem-core"), probe_set)
    configs = {name: store.read_config(name) for name in records.CONFIG_NAMES}
    return run(seeded(probe_set, configs, embedder=vectors), probe_set, run_at(probe_set))
