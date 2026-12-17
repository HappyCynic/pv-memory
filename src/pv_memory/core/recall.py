# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Recall over the index: candidates, filters, scoring, thresholds, budget and abstention (design: Read path).

Also the context bootstrap and lineage, as core functions the read tools wrap (add-read-tools), and the use
signals that feed activation. Everything here reads the index and the journal; nothing writes a store.

1. Domains the query falls in add authority hints.
2. Candidates: full-text (BM25) and, with an embedder, vector search, expanded one hop along entity links.
3. Filters: the read gate in the rules engine (validity window, quarantine, scope, suppression, mastered
   predicates, and a current approval for procedures, so proposed, retired and edited skills are never recalled).
   Validity windows come from the deterministic currency resolver, so a newer claim closes an older one even
   before the reconciler writes its valid_to.
4. Score: ACT-R activation, with relevance to the query as the similarity term.
5. Thresholds and budget: the answer threshold, then the token budget, protected claims first and then highest
   activation first; an item too large for what is left is skipped and the fill goes on. Current semantic and
   procedural records are forgotten only by volume, when they do not fit (ADR-017); an episode below its type's tau
   drops out in current mode and stays reachable by historical and as_of recall. Anything left out is counted and
   hinted. Nothing over the answer threshold means an explicit abstention; matches left out only for size are not
   one.
6. Journal: every retrieval is logged; it counts as a use only after feedback or a citation.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from pv_memory.core import canonical, indexing, records, supersession, text
from pv_memory.core import labels as label_list
from pv_memory.core.activation import activation, base_level
from pv_memory.core.approvals import ApprovalState, approvable_text, content_rev, inbox_rev, record_approval
from pv_memory.core.authority import Registry
from pv_memory.core.labels import Labels
from pv_memory.core.rules import Refusal, read_engine
from pv_memory.core.types import MemoryType, RecallMode, Review, Signal
from pv_memory.storage.canonicalizers import Canonicalizer
from pv_memory.storage.index import Index, Indexed
from pv_memory.storage.journal import Journal
from pv_memory.storage.port import Store
from pv_memory.storage.wal import Wal

# Starting values when the policies config leaves a recall setting out (design: Read path).
DEFAULTS: Mapping[str, Any] = {
    "budget_tokens": 1500, "bootstrap_budget_tokens": 200, "answer_threshold": 0.7, "candidate_limit": 100,
    "beta_rel": 1.0, "beta_range": 0.3, "tau_range_days": 30.0, "beta_sal": 0.5, "s_max": 0.8, "beta_trust": 2.0,
    "lag_floor_days": 0.1, "hybrid_k": 20, "hot_margin": 1.0, "stable_predicates": (),
}
# Types whose current records stay eligible however cold: only the budget forgets them (ADR-017).
FORGET_BY_VOLUME = frozenset({MemoryType.SEMANTIC, MemoryType.PROCEDURAL})
OVERFLOW_HINT = ("{n} more matching items did not fit the token budget. Ask a narrower question, or call "
                 "memory_search for every match.")
# Types recalled only with the user's approval. A lapsed procedure is withheld; a lapsed pin is returned with
# `approval: lapsed`, so the user's own edit never hides it while no tool can re-approve it (until Phase 2).
APPROVED_TYPES = frozenset({MemoryType.PROCEDURAL, MemoryType.PINNED})
# Signals and events that count as a use of an item, and those that add distrust.
USE_KINDS = (Signal.USED.value, Signal.CONFIRMED.value, "cited", "corroborated")
DISTRUST_KINDS = (Signal.CONTRADICTED.value, Signal.WRONG.value)
RETRIEVED = "retrieved"
# Who wrote an index row that is still only in the write-ahead log; recall reports it as status pending_commit.
PENDING_COMMIT = "pending_commit"
DAY = 86400.0


class Refused(PermissionError):
    """A request core will not serve, with a refusal written for the agent."""

    def __init__(self, refusal: Refusal):
        super().__init__(refusal.message)
        self.refusal = refusal


@dataclass
class Memory:
    """What recall reads: the index (records and the configs cached with them), the journal, and the episodes
    store for lineage. `store` names the core store's part of the index; `wal` is the write-ahead log the write
    tools append to (the read path only reports what it holds)."""

    index: Index
    journal: Journal
    store: str = "mem-core"
    episodes: Store | None = None
    suppressed: frozenset[str] = frozenset()
    wal: Wal | None = None
    episodes_store: str = "mem-episodes"
    canonicalizer: Canonicalizer | None = None

    def config(self, name: str) -> dict[str, Any]:
        return self.index.config(self.store, name) or {}

    def settings(self) -> dict[str, Any]:
        return {**DEFAULTS, **(self.config("policies").get("recall") or {})}

    def registry(self) -> Registry:
        return Registry.from_config(self.config("authorities"))

    def labels(self) -> Labels:
        """The deployment's sensitivity labels, from the scopes config (the built-in six when it defines none)."""
        return label_list.from_scopes(self.config("scopes"))

    def read_labels(self, client: str) -> frozenset[str]:
        clients = self.config("scopes").get("clients") or {}
        if client not in clients:
            raise Refused(Refusal(
                rule="unknown_client",
                message=f"{client!r} is not a client in this deployment's scopes config.",
                allowed=tuple(sorted(clients)),
                instruction="Tell the user this client is not configured. Do not retry under another client's name.",
            ))
        return frozenset(clients[client].get("read_labels") or ())


@dataclass(frozen=True)
class Scored:
    row: Indexed
    kind: MemoryType
    relevance: float
    activation: float
    window: tuple[date | None, date | None]
    protected: bool = False


@dataclass
class RecallResult:
    abstained: bool
    items: list[dict[str, Any]]
    authority_hints: list[dict[str, str]]
    budget_used_tokens: int
    left_out: int = 0
    overflow_hint: str | None = None
    references: dict[str, dict[str, Any]] = field(default_factory=dict)  # each cited reference's label, once

    def to_dict(self) -> dict[str, Any]:
        out = {"abstained": self.abstained, "items": self.items, "authority_hints": self.authority_hints,
               "budget_used_tokens": self.budget_used_tokens, "left_out": self.left_out}
        if self.overflow_hint is not None:
            out["overflow_hint"] = self.overflow_hint
        if self.references:
            out["references"] = self.references
        return out


def tokens(item: Mapping[str, Any]) -> int:
    """A token estimate for one returned item: about four characters per token."""
    return math.ceil(len(json.dumps(item, ensure_ascii=False, default=str)) / 4)


class _Snapshot:
    """The core store as the index holds it now, with each claim's validity window after currency resolution."""

    def __init__(self, memory: Memory):
        self.rows = {row.item.record_id: row for row in memory.index.rows(memory.store)}
        self.aliases = canonical.alias_map(r.item.record for r in self.rows.values() if r.item.record_type == "entity")
        self.windows = _windows(self.rows.values(), self.aliases)
        self.words = {rid: set(text.words(f"{row.item.text} {indexing.keys_of(row.item.record)} "
                                          f"{self._entity_words(row.item.record)}"))
                      for rid, row in self.rows.items()}
        self.df: Counter[str] = Counter(w for ws in self.words.values() for w in ws)

    def _entity_words(self, record: Mapping[str, Any]) -> str:
        """A claim written under an alias is also found by its entity's name."""
        subject = str(record.get("subject") or "")
        entity = self.aliases.get(subject, subject)
        return entity.replace("-", " ") if entity != subject else ""

    def idf(self, word: str) -> float:
        n, df = len(self.rows), self.df.get(word, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def relevance(self, record_id: str, query_words: Sequence[str]) -> float:
        """IDF-weighted share of the query's content words the item contains: 1 when it has them all, near 0
        when it shares only a common word such as a person's name."""
        if not query_words:
            return 0.0
        weights = {w: self.idf(w) for w in set(query_words)}
        total = sum(weights.values())
        have = sum(weight for w, weight in weights.items() if w in self.words[record_id])
        return have / total if total else 0.0


def _windows(rows: Iterable[Indexed], aliases: Mapping[str, str] | None = None,
             ) -> dict[str, tuple[date | None, date | None]]:
    """Each record's validity window after currency resolution. Versions are grouped by entity, so a claim written
    under an alias counts as its entity's; a claim merged into another is closed where it starts, so it stays in
    history but out of current recall."""
    aliases = aliases or {}
    windows: dict[str, tuple[date | None, date | None]] = {}
    versions = []
    for row in rows:
        record = row.item.record
        start, end = records.as_date(record.get("valid_from")), records.as_date(record.get("valid_to"))
        if record.get("merged_into") and start is not None:
            windows[row.item.record_id] = (start, start)
            continue
        windows[row.item.record_id] = (start, end)
        recorded = records.as_datetime(record.get("recorded_at"))
        if records.memory_type_of(record) is MemoryType.SEMANTIC and start and recorded and record.get("subject") \
                and not held(record):
            subject = str(record["subject"])
            versions.append(supersession.ClaimVersion(row.item.record_id, aliases.get(subject, subject),
                                                      str(record.get("predicate")), str(record.get("cardinality")),
                                                      start, recorded))
    for record_id, resolution in supersession.resolve(versions).items():
        start, end = windows[record_id]
        if resolution.valid_to is not None and (end is None or resolution.valid_to < end):
            windows[record_id] = (start, resolution.valid_to)
    return windows


def citing(rows: Iterable[Indexed], note_id: str) -> list[Indexed]:
    """The claims recorded from an inbox note: those whose evidence names it, oldest first."""
    found = [r for r in rows if records.memory_type_of(r.item.record) is MemoryType.SEMANTIC
             and note_id in (r.item.record.get("evidence") or ())]
    return sorted(found, key=lambda r: (str(r.item.record.get("recorded_at") or ""), r.item.record_id))


def quoted(claim: Mapping[str, Any], note: Mapping[str, Any]) -> bool:
    """Whether the words a claim quotes are still in the note."""
    words = str(claim.get("note_quote") or claim.get("user_quote") or "").strip()
    return bool(words) and words in str(note.get("body") or "")


def note_claim_status(claim: Mapping[str, Any], note: Mapping[str, Any]) -> str:
    """A claim's state as listed with its inbox note: rejected, no longer in the note (so approving the note
    rejects it), held for the note's verdict, or live."""
    if claim.get("ratification") == "rejected":
        return "rejected"
    if not quoted(claim, note):
        return "no_longer_in_note"
    return "held" if claim.get("ratification") == "pending" else "live"


def held(record: Mapping[str, Any]) -> bool:
    """A client inference stored with an override reason that the user has not ratified (pending or rejected):
    never recalled and never current."""
    return record.get("ratification") in ("pending", "rejected")


def _candidates(memory: Memory, snapshot: _Snapshot, query: str, limit: int) -> dict[str, float]:
    """Candidate ids with their vector similarity (0 without an embedder): BM25 and vector hits, then one hop
    along entity links."""
    found: dict[str, float] = {}
    if fts := text.fts_query(query):
        found.update(dict.fromkeys(memory.index.match(memory.store, fts, limit), 0.0))
    for record_id, similarity in memory.index.nearest_scored(memory.store, query, limit):
        found[record_id] = max(found.get(record_id, 0.0), similarity)
    hits = list(found)
    linked = {target for rid in hits if rid in snapshot.rows for _, target in snapshot.rows[rid].item.edges}
    linked |= set(hits)
    for rid, row in snapshot.rows.items():
        if len(found) >= limit:
            break
        if rid not in found and any(target in linked for _, target in row.item.edges):
            found[rid] = 0.0
    return {rid: sim for rid, sim in found.items() if rid in snapshot.rows}


def _activation(memory: Memory, row: Indexed, kind: MemoryType, relevance: float, settings: Mapping[str, Any],
                now: datetime) -> float:
    d, _ = records.type_policy(memory.config("policies"), kind)
    record = row.item.record
    uses = memory.journal.times(memory.store, row.item.record_id, USE_KINDS)
    created = records.created_at(record)
    if created is not None:
        uses.append(created.timestamp())
    base, range_days = 0.0, 0.0
    if d is not None and uses:
        lags = [max((now.timestamp() - at) / DAY, 0.0) for at in uses]
        base = base_level(lags, lifetime_days=max(lags), n_uses=len(lags), d=d, k=int(settings["hybrid_k"]),
                          floor=float(settings["lag_floor_days"]))
        range_days = (max(uses) - min(uses)) / DAY
    distrust = min(1.0, 0.5 * len(memory.journal.times(memory.store, row.item.record_id, DISTRUST_KINDS)))
    raw = record.get("salience")
    salience = float(raw) if isinstance(raw, int | float) else 0.0
    return activation(base, range_days=range_days, salience=salience, similarity=relevance, distrust=distrust,
                      beta_range=settings["beta_range"], tau_range_days=settings["tau_range_days"],
                      beta_sal=settings["beta_sal"], s_max=settings["s_max"], beta_rel=settings["beta_rel"],
                      beta_trust=settings["beta_trust"])


def _readable(memory: Memory, snapshot: _Snapshot, ids: Iterable[str], *, read_labels: frozenset[str],
              blocked: frozenset[str], at: date | None, types: Iterable[str] | None) -> list[tuple[Indexed, MemoryType]]:
    """Items that pass the read gate, of the requested memory types."""
    engine, gate = read_engine()
    wanted = set(types) if types else None
    labels = memory.labels()
    out = []
    for rid in ids:
        row = snapshot.rows[rid]
        kind = records.memory_type_of(row.item.record)
        if kind is None or (wanted is not None and kind.value not in wanted):
            continue
        ctx = {"record_id": rid, "window": snapshot.windows.get(rid), "at": at,
               "quarantined": kind is MemoryType.QUARANTINE or held(row.item.record), "label": labels.of(row.item.record),
               "label_defined": labels.defines(labels.of(row.item.record)),
               "read_labels": read_labels, "suppressed": memory.suppressed,
               "predicate": row.item.record.get("predicate"), "blocked_predicates": blocked,
               "approval": record_approval(row.item.record).value if kind in APPROVED_TYPES else None,
               "lapse_flagged": kind is MemoryType.PINNED}
        if engine.evaluate(gate, ctx).allowed:
            out.append((row, kind))
    return out


def compact(row: Indexed, kind: MemoryType, window: tuple[date | None, date | None]) -> dict[str, Any]:
    """The form recall returns: dated evidence with its attribution, never file bytes."""
    record = row.item.record
    item = {"id": row.item.record_id, "type": kind.value, "statement": records.statement_of(record),
            "attribution": record.get("attribution"), "valid_from": window[0], "valid_to": window[1],
            "trust": record.get("trust"), "evidence": record.get("evidence"), "attachments": record.get("attachments"),
            "references": record.get("references")}
    if kind is MemoryType.PINNED and record_approval(record) is ApprovalState.LAPSED:
        item["approval"] = ApprovalState.LAPSED.value
    if row.authored_by == PENDING_COMMIT:
        item["status"] = PENDING_COMMIT
    return {k: (v.isoformat() if isinstance(v, date) else v) for k, v in item.items() if v not in (None, [], "")}


def reference_entry(memory: Memory, reference_id: str, labels: frozenset[str]) -> dict[str, Any]:
    """What a read shows of a cited Reference: its domain and label, or `found: false` when it is missing or
    outside the client's read labels. Never its external id, which only memory_get returns."""
    row = memory.index.get(memory.store, reference_id)
    if row is None or row.item.record_type != "reference" or memory.labels().of(row.item.record) not in labels:
        return {"found": False}
    record = row.item.record
    return {"domain": record.get("domain"), "label": record.get("label")}


def _new_references(memory: Memory, item: Mapping[str, Any], table: Mapping[str, Any],
                    labels: frozenset[str]) -> dict[str, dict[str, Any]]:
    return {rid: reference_entry(memory, rid, labels) for rid in item.get("references") or () if rid not in table}


def _fill(scored: Sequence[Scored], budget: int, memory: Memory | None = None, labels: frozenset[str] = frozenset(),
          table: dict[str, dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], int, int]:
    """Items in order, each one that fits the budget left: (items, tokens used, number left out). An item too large
    for what is left is skipped, not a stop, so one oversized note cannot empty the result. With a `table`, the
    labels of the references an item cites are added to it the first time, and count in that item's cost."""
    items: list[dict[str, Any]] = []
    used = left_out = 0
    for s in scored:
        item = compact(s.row, s.kind, s.window)
        added = _new_references(memory, item, table, labels) if memory is not None and table is not None else {}
        cost = tokens(item) + sum(tokens({rid: entry}) for rid, entry in added.items())
        if used + cost > budget:
            left_out += 1
            continue
        items.append(item)
        used += cost
        if table is not None:
            table.update(added)
    return items, used, left_out


def _at(mode: RecallMode, as_of: date | None, now: datetime) -> date | None:
    if mode is RecallMode.HISTORICAL:
        return None
    if mode is RecallMode.AS_OF:
        if as_of is None:
            raise ValueError("as_of mode needs an as_of date")
        return as_of
    return now.date()


def _protected(record: Mapping[str, Any], kind: MemoryType, stable: frozenset[str]) -> bool:
    """A claim the budget keeps first: its predicate is on the stable list, or the user marked it core."""
    return kind is MemoryType.SEMANTIC and (record.get("core") is True or record.get("predicate") in stable)


def _matches(memory: Memory, query: str, *, client: str, recall_mode: RecallMode, as_of: date | None,
             types: Sequence[str] | None, now: datetime, exhaustive: bool) -> tuple[list[Scored], list[dict[str, str]]]:
    """Readable items over the answer threshold, protected claims first, then by activation, with the query's
    authority hints. Exhaustive matching lifts the candidate limit and tau."""
    settings, registry = memory.settings(), memory.registry()
    read_labels = memory.read_labels(client)
    hints = [h.to_dict() for h in registry.for_client(client).hints(query)]
    snapshot = _Snapshot(memory)
    query_words = text.words(query)
    limit = max(len(snapshot.rows), 1) if exhaustive else int(settings["candidate_limit"])
    candidates = _candidates(memory, snapshot, query, limit)
    readable = _readable(memory, snapshot, candidates, read_labels=read_labels, blocked=registry.blocked_predicates,
                         at=_at(recall_mode, as_of, now), types=types)
    policies, stable = memory.config("policies"), frozenset(settings["stable_predicates"] or ())
    scored = []
    for row, kind in readable:
        rid = row.item.record_id
        relevance = max(snapshot.relevance(rid, query_words), candidates[rid])
        if relevance < settings["answer_threshold"]:
            continue
        score = _activation(memory, row, kind, relevance, settings, now)
        _, tau = records.type_policy(policies, kind)
        if (not exhaustive and recall_mode is RecallMode.CURRENT and kind not in FORGET_BY_VOLUME
                and tau is not None and score < tau):
            continue
        scored.append(Scored(row, kind, relevance, score, snapshot.windows.get(rid, (None, None)),
                             _protected(row.item.record, kind, stable)))
    scored.sort(key=lambda s: (not s.protected, -s.activation, s.row.item.record_id))
    return scored, hints


def recall(memory: Memory, query: str, *, client: str, mode: str = "current", as_of: date | None = None,
           types: Sequence[str] | None = None, budget_tokens: int | None = None,
           now: datetime | None = None) -> RecallResult:
    now = now or datetime.now(UTC)
    scored, hints = _matches(memory, query, client=client, recall_mode=RecallMode(mode), as_of=as_of, types=types,
                             now=now, exhaustive=False)
    table: dict[str, dict[str, Any]] = {}
    items, used, left_out = _fill(scored, budget_tokens or int(memory.settings()["budget_tokens"]), memory,
                                  memory.read_labels(client), table)
    memory.journal.record(memory.store, [i["id"] for i in items], RETRIEVED, now.timestamp(), client)
    # Abstaining means nothing matched; matches left out for size are hinted instead.
    return RecallResult(not scored, items, hints, used, left_out,
                        OVERFLOW_HINT.format(n=left_out) if left_out else None, table)


def search(memory: Memory, query: str, *, client: str, types: Sequence[str] | None = None,
           now: datetime | None = None) -> RecallResult:
    """Every current match over the answer threshold, with no token budget, candidate limit or tau: what recall
    left out stays findable. Slow on a large store, since it scores every matching record."""
    now = now or datetime.now(UTC)
    scored, hints = _matches(memory, query, client=client, recall_mode=RecallMode.CURRENT, as_of=None, types=types,
                             now=now, exhaustive=True)
    items = [compact(s.row, s.kind, s.window) for s in scored]
    labels, table = memory.read_labels(client), dict[str, dict[str, Any]]()
    for item in items:
        table.update(_new_references(memory, item, table, labels))
    memory.journal.record(memory.store, [i["id"] for i in items], RETRIEVED, now.timestamp(), client)
    return RecallResult(not items, items, hints, sum(tokens(i) for i in items), references=table)


def feedback(memory: Memory, ids: Sequence[str], signal: str, *, client: str, now: datetime | None = None) -> None:
    """Record a client's report on recalled items. Used and confirmed count as uses; contradicted and wrong add
    distrust."""
    at = (now or datetime.now(UTC)).timestamp()
    memory.journal.record(memory.store, ids, Signal(signal).value, at, client)


def cite(memory: Memory, ids: Sequence[str], *, client: str, now: datetime | None = None) -> None:
    """Record that a later write cited these items as evidence, which counts as a use."""
    memory.journal.record(memory.store, ids, "cited", (now or datetime.now(UTC)).timestamp(), client)


@dataclass
class Context:
    handle: str
    pinned: list[dict[str, Any]]
    hot_claims: list[dict[str, Any]]
    handoffs: list[dict[str, Any]]
    authority: list[dict[str, Any]]
    pending_review: int
    budget_used_tokens: int
    left_out: int
    topic: str | None = None
    onboarding: str | None = None
    onboarding_hint: str | None = None
    references: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"handle": self.handle, "topic": self.topic, "pinned": self.pinned,
                               "hot_claims": self.hot_claims,
               "handoffs": self.handoffs, "authority": self.authority, "pending_review": self.pending_review,
               "budget_used_tokens": self.budget_used_tokens, "left_out": self.left_out}
        if self.onboarding:
            out["onboarding"] = self.onboarding
            out["onboarding_hint"] = self.onboarding_hint
        if self.references:
            out["references"] = self.references
        return out


def context(memory: Memory, *, client: str, topic: str | None = None, budget_tokens: int | None = None,
            now: datetime | None = None) -> Context:
    """The wake-up bootstrap: pinned items, then hot claims for the topic, within the bootstrap budget; open
    handoffs, the authority summary, the pending review count and a handle for later calls. Current-mode
    filters apply to everything returned."""
    now = now or datetime.now(UTC)
    settings, registry = memory.settings(), memory.registry()
    read_labels = memory.read_labels(client)
    snapshot = _Snapshot(memory)
    readable = _readable(memory, snapshot, snapshot.rows, read_labels=read_labels,
                         blocked=registry.blocked_predicates, at=now.date(),
                         types=[MemoryType.PINNED.value, MemoryType.SEMANTIC.value])
    topic_words = text.words(topic or "")
    pinned, hot = [], []
    policies = memory.config("policies")
    for row, kind in readable:
        window = snapshot.windows.get(row.item.record_id, (None, None))
        if kind is MemoryType.PINNED:
            moment = records.created_at(row.item.record)
            pinned.append((moment.timestamp() if moment else 0.0, Scored(row, kind, 0.0, 0.0, window)))
            continue
        relevance = snapshot.relevance(row.item.record_id, topic_words) if topic_words else 0.0
        if topic_words and relevance <= 0:
            continue
        score = _activation(memory, row, kind, relevance, settings, now)
        _, tau = records.type_policy(policies, kind)
        if tau is not None and score >= tau + settings["hot_margin"]:
            hot.append(Scored(row, kind, relevance, score, window))
    ordered = [s for _, s in sorted(pinned, key=lambda p: (p[0], p[1].row.item.record_id))]
    ordered += sorted(hot, key=lambda s: (-s.activation, s.row.item.record_id))
    table: dict[str, dict[str, Any]] = {}
    items, used, left_out = _fill(ordered, budget_tokens or int(settings["bootstrap_budget_tokens"]), memory,
                                  read_labels, table)
    pinned_ids = {s.row.item.record_id for s in ordered if s.kind is MemoryType.PINNED}
    pending = review(memory, client=client, limit=0)["remaining"]  # every item memory_review would list
    handle = memory.journal.mint(client, topic, now.timestamp())
    memory.journal.record(memory.store, [i["id"] for i in items], RETRIEVED, now.timestamp(), client)
    ttl = float((((policies.get("types") or {}).get("working") or {}).get("ttl_hours")) or 72)
    handoffs = [{"task": c["task"], "client": c["client"], "saved_at": datetime.fromtimestamp(
        float(str(c["saved_at"])), UTC).isoformat()} for c in memory.journal.checkpoints(now.timestamp() - ttl * 3600)]
    return Context(handle.handle, [i for i in items if i["id"] in pinned_ids],
                   [i for i in items if i["id"] not in pinned_ids], handoffs=handoffs, authority=registry.for_client(client).summary(),
                   pending_review=pending, budget_used_tokens=used, left_out=left_out, topic=topic,
                   onboarding=_onboarding_status(memory, client), onboarding_hint=_onboarding_hint(client),
                   references=table)


def _onboarding_status(memory: Memory, client: str) -> str | None:
    from pv_memory.core import onboarding

    return onboarding.status(memory, client)


def _onboarding_hint(client: str) -> str:
    from pv_memory.core import onboarding

    return onboarding.hint(client)


def _unknown(reason: str) -> dict[str, str]:
    return {"unknown": reason}


def _inbox_link(memory: Memory, note_id: str) -> dict[str, Any]:
    """An inbox note cited as evidence: the note, what it is about, who drafted it and whether it is settled."""
    row = memory.index.get(memory.store, note_id)
    if row is None:
        return {"note": note_id, **_unknown("no inbox note with this id was found; it may have been deleted")}
    note = row.item.record
    link = {"note": note_id, "about": note.get("about"), "drafted_by": note.get("drafted_by"),
            "ingested": note.get("ingested") is True}
    return {k: v for k, v in link.items() if v is not None}


def _drafter(memory: Memory, cited: Sequence[str]) -> str | None:
    for note_id in cited:
        row = memory.index.get(memory.store, str(note_id)) if str(note_id).startswith("inb-") else None
        if row is not None and row.item.record.get("drafted_by"):
            return str(row.item.record["drafted_by"])
    return None


def why(memory: Memory, record_id: str, *, client: str | None = None) -> dict[str, Any]:
    """Lineage of a claim: its evidence episodes, the user's quote, the client and the changeset. Each link is
    present or explicitly marked unknown, with the reason. With a client, a record that client may not read
    answers like a missing one."""
    row = memory.index.get(memory.store, record_id)
    if row is not None and client is not None and not get(memory, record_id, client=client)["found"]:
        return {"id": record_id, "found": False, "message": NOT_FOUND}
    if row is None:
        return {"id": record_id, "found": False,
                "message": f"No record {record_id} is in memory; it may have been deleted or never stored."}
    record = row.item.record
    sections: dict[str, dict[str, Any]] = {}
    if memory.episodes is not None:
        for log in memory.episodes.records("episode-log"):
            for section in log.get("sections") or []:
                if section.get("block_id"):
                    sections[section["block_id"]] = {"episode": section["block_id"], "date": str(log.get("date")),
                                                     "time": section.get("time"), "client": log.get("client"),
                                                     "summary": section.get("summary"),
                                                     "quotes": section.get("quotes", [])}
    evidence: list[dict[str, Any]] | dict[str, str]
    cited = record.get("evidence") or []
    if not cited:
        evidence = _unknown("the claim cites no episode")
    else:
        evidence = [_inbox_link(memory, ep) if str(ep).startswith("inb-") else sections.get(ep) or {"episode": ep, **_unknown(
            "the episodes store is not open" if memory.episodes is None else "no episode with this id was found")}
            for ep in cited]
    quote = record.get("user_quote")
    client = record.get("source_client")
    if record.get("note_quote"):  # a client drafted the words; the user approved the note, not these words
        extra = {"note_quote": record["note_quote"]}
        quote_link: Any = _unknown(f"the words were drafted by {_drafter(memory, cited) or 'a client'}; the user "
                                   "settles the note they are in")
    else:
        extra = {}
        quote_link = quote if quote else _unknown("the claim carries no user_quote")
    return {
        "id": record_id,
        "found": True,
        "statement": records.statement_of(record),
        "revision": row.item.revision,
        "authored_by": row.authored_by,
        "evidence": evidence,
        "user_quote": quote_link, **extra,
        "client": client if client else _unknown("the claim names no source_client"),
        "changeset": _unknown("changesets are recorded by the write path (Phase 2); none exists for this record"),
        "superseded_by": record.get("superseded_by"),
    }


def by_client(memory: Memory, handle: str) -> str:
    """The client a context handle was minted for. Refuses an unknown handle."""
    found = memory.journal.handle(handle)
    if found is None:
        raise Refused(Refusal(rule="unknown_handle", message="This handle was not issued by this server.",
                              allowed=("memory_context",),
                              instruction="Call memory_context for a new handle. Do not reuse another session's."))
    return found.client


NOT_FOUND = "No record with this id is available to this client. It may not exist, or it may be outside what this client may read."
# Verdicts memory_verdict accepts for each kind of pending item.
VERDICTS = {"conflict": ("approve", "reject", "change", "skip"), "quarantine": ("approve", "reject", "skip"),
            "override": ("ratify", "reject", "skip"), "pin_request": ("approve", "change", "reject", "skip"),
            "skill_proposal": ("approve", "change", "skip"), "feedback": ("approve", "change", "skip"),
            "config_change": ("approve", "change", "reject", "skip"), "inbox": ("approve", "reject", "skip"),
            "alias": ("approve", "reject", "skip")}
# A journal event that settles a record's wrong or contradicted signal: the user reviewed it.
REVIEWED = "reviewed"
# The review queue's order (recall spec: Review queue).
REVIEW_ORDER = ("conflict", "quarantine", "override", "pin_request", "config_change", "inbox", "alias", "feedback",
                "skill_proposal")


def get(memory: Memory, record_id: str, *, client: str, include: Sequence[str] = (),
        now: datetime | None = None) -> dict[str, Any]:
    """One record by id, through the read gate in historical mode, so superseded records stay reachable while
    quarantined, out-of-scope, unapproved and suppressed ones do not. A withheld id answers exactly like a missing
    one. `include` adds evidence, history (every version of the claim's subject and predicate, oldest first),
    lineage, attachment metadata and cited references (with the master's id, returned nowhere else)."""
    now = now or datetime.now(UTC)
    registry, snapshot = memory.registry(), _Snapshot(memory)
    labels = memory.read_labels(client)

    def readable(ids: Iterable[str]) -> list[tuple[Indexed, MemoryType]]:
        return _readable(memory, snapshot, ids, read_labels=labels, blocked=registry.blocked_predicates, at=None,
                         types=None)

    found = readable([record_id]) if record_id in snapshot.rows else []
    if not found:
        return {"id": record_id, "found": False, "message": NOT_FOUND}
    row, kind = found[0]
    out: dict[str, Any] = {"id": record_id, "found": True,
                           "item": compact(row, kind, snapshot.windows.get(record_id, (None, None)))}
    lineage = why(memory, record_id) if {"evidence", "lineage"} & set(include) else {}
    if "evidence" in include:
        out["evidence"] = lineage["evidence"]
    if "lineage" in include:
        out["lineage"] = {k: v for k, v in lineage.items() if k not in ("id", "found", "statement", "evidence")}
    if "history" in include:
        record = row.item.record
        same = [rid for rid, r in snapshot.rows.items() if record.get("subject") is not None
                and r.item.record.get("subject") == record.get("subject")
                and r.item.record.get("predicate") == record.get("predicate")]
        versions = readable(same)
        versions.sort(key=lambda v: (str(v[0].item.record.get("valid_from") or ""), v[0].item.record_id))
        out["history"] = [compact(r, k, snapshot.windows.get(r.item.record_id, (None, None))) for r, k in versions]
    if "attachments" in include:
        out["attachments"] = [_attachment(memory, aid, labels) for aid in row.item.record.get("attachments") or []]
    if "references" in include:
        out["references"] = [_reference(memory, rid, labels) for rid in row.item.record.get("references") or []]
    memory.journal.record(memory.store, [record_id], RETRIEVED, now.timestamp(), client)
    return out


# What a client sees of an attachment: never its bytes, extracted text, upload target or a download URL.
ATTACHMENT_FIELDS = ("id", "name", "mime_type", "size", "digest", "extraction")


def _attachment(memory: Memory, attachment_id: str, labels: frozenset[str]) -> dict[str, Any]:
    """An attachment's metadata, or only its id when it is missing or outside the client's read labels."""
    row = memory.index.get(memory.store, attachment_id)
    if row is None or memory.labels().of(row.item.record) not in labels:
        return {"id": attachment_id, "found": False}
    record = row.item.record
    return {k: record[k] for k in ATTACHMENT_FIELDS if record.get(k) is not None}


# What a client sees of a cited Reference, and the only place its external_id is returned.
REFERENCE_FIELDS = ("id", "domain", "authority", "label", "external_id", "status")


def _reference(memory: Memory, reference_id: str, labels: frozenset[str]) -> dict[str, Any]:
    """A cited Reference, or only its id when it is missing or outside the client's read labels."""
    row = memory.index.get(memory.store, reference_id)
    if row is None or row.item.record_type != "reference" or memory.labels().of(row.item.record) not in labels:
        return {"id": reference_id, "found": False}
    record = row.item.record
    return {k: record[k] for k in REFERENCE_FIELDS if record.get(k) is not None}


def alias_question(record: Mapping[str, Any]) -> str:
    return f"Is {record.get('alias_name') or record.get('alias')} ({record.get('alias')}) the same as {record.get('entity')}?"


def _pending_kind(record: Mapping[str, Any], kind: MemoryType | None) -> tuple[str, dict[str, Any], tuple[int, str]] | None:
    """What a record is in the review queue, the fields shown with it, and its place in the queue's order."""
    rid = str(record.get("id") or record.get("name") or "")
    if kind is MemoryType.QUARANTINE and record.get("review", Review.PENDING.value) == Review.PENDING.value:
        expires = str(record.get("expires_at") or "")
        extra = {"source_kind": record.get("source_kind"), "expires_at": expires, "flag": record.get("flag"),
                 "family": record.get("family")}
        return "quarantine", extra, (REVIEW_ORDER.index("quarantine"), expires)
    if kind is MemoryType.SEMANTIC and record.get("ratification") == "pending":
        extra = {"client": record.get("source_client"), "override_reason": record.get("override_reason")}
        return "override", extra, (REVIEW_ORDER.index("override"), str(record.get("recorded_at") or ""))
    if record.get("type") == "pin_request" and record.get("review", Review.PENDING.value) == Review.PENDING.value:
        extra = {"client": record.get("requested_by"), "user_quote": record.get("user_quote")}
        return "pin_request", extra, (REVIEW_ORDER.index("pin_request"), str(record.get("requested_at") or ""))
    if record.get("type") == "alias_proposal" and record.get("review", Review.PENDING.value) == Review.PENDING.value:
        extra = {"alias": record.get("alias"), "entity": record.get("entity"), "client": record.get("requested_by")}
        return "alias", extra, (REVIEW_ORDER.index("alias"), str(record.get("requested_at") or ""))
    if kind is MemoryType.PROCEDURAL and (record.get("metadata") or {}).get("status") == "proposed":
        return "skill_proposal", {}, (REVIEW_ORDER.index("skill_proposal"), rid)
    return None


def review(memory: Memory, *, client: str, kinds: Sequence[str] | None = None, limit: int = 1) -> dict[str, Any]:
    """Pending items for the user to settle, within the client's read labels, in REVIEW_ORDER: conflicts,
    quarantine items soonest to expire, inferences held for ratification, pin requests, configuration proposals,
    inbox notes not yet ingested, alias questions, records marked wrong or contradicted, and proposed skills by name.
    Each carries the revision a verdict must quote and the verdicts the
    client's scope allows."""
    labels = memory.read_labels(client)
    deployment = memory.labels()
    may_judge = bool((memory.config("scopes").get("clients") or {}).get(client, {}).get("verdicts"))
    wanted = set(kinds) if kinds else set(REVIEW_ORDER)
    pending: list[tuple[int, str, str, dict[str, Any]]] = []
    snapshot = _Snapshot(memory)
    open_notes = {rid for rid, row in snapshot.rows.items()
                  if row.item.record_type == "inbox_note" and row.item.record.get("ingested") is not True}
    for rid, row in snapshot.rows.items():
        record = row.item.record
        if rid in memory.suppressed or deployment.of(record) not in labels:
            continue
        if record.get("ratification") == "pending" and open_notes & set(record.get("evidence") or ()):
            continue  # settled by the verdict on the inbox note it quotes, listed with that note
        found = _pending_kind(record, records.memory_type_of(record))
        if found is None or found[0] not in wanted:
            continue
        name, extra, order = found
        if name == "alias":  # the question, and the facts it would join, as far as this client may read them
            extra = {**extra, "claims": [
                {"id": cid, "statement": records.statement_of(c.item.record)}
                for cid, c in snapshot.rows.items()
                if c.item.record_type == "semantic" and c.item.record.get("subject") == record.get("alias")
                and deployment.of(c.item.record) in labels and not held(c.item.record)]}
        item = {"id": rid, "kind": name, "statement": alias_question(record) if name == "alias"
                else records.statement_of(record),
                "rev": content_rev(approvable_text(record)),
                "verdicts": list(VERDICTS.get(name, ())) if may_judge else [], **extra}
        pending.append((order[0], order[1], rid, {k: v for k, v in item.items() if v not in (None, "")}))
    if "conflict" in wanted and memory.wal is not None:
        rows = _Snapshot(memory).rows
        for c in memory.wal.conflicts():
            target = rows.get(c.record_id)
            if target is None or deployment.of(target.item.record) not in labels:
                continue
            item = {"id": c.conflict_id, "kind": "conflict", "record": c.record_id, "field": c.field,
                    "statement": f"{c.field} of {c.record_id}: you changed it to {c.user!r}; pv-memory would set "
                                 f"{c.ours!r} (it was {c.base!r})",
                    "base": c.base, "user": c.user, "ours": c.ours, "rev": conflict_rev(c),
                    "verdicts": list(VERDICTS.get("conflict", ())) if may_judge else []}
            pending.append((REVIEW_ORDER.index("conflict"), f"{c.created_at:020.6f}", c.conflict_id, item))
    if "config_change" in wanted and memory.wal is not None:
        from pv_memory.core import configuration

        current = configuration.snapshot(memory)
        for proposal in memory.wal.proposals():
            item = {**configuration.review_item(memory, proposal, current),
                    "verdicts": list(VERDICTS["config_change"]) if may_judge else []}
            pending.append((REVIEW_ORDER.index("config_change"), str(proposal["id"]), proposal["id"],
                            {k: v for k, v in item.items() if v not in (None, "")}))
    if "inbox" in wanted:
        rows = snapshot.rows
        for rid, row in rows.items():
            note = row.item.record
            if row.item.record_type != "inbox_note" or note.get("ingested") is True or rid in memory.suppressed \
                    or deployment.of(note) not in labels:
                continue
            item = {"id": rid, "kind": "inbox", "statement": str(note.get("body") or "").strip(),
                    "rev": inbox_rev(note), "verdicts": list(VERDICTS["inbox"]) if may_judge else [],
                    "drafted_by": note.get("drafted_by"), "about": note.get("about"),
                    "source_kind": note.get("source_kind"),
                    "references": [{"id": ref_id, **reference_entry(memory, ref_id, labels)}
                                   for ref_id in note.get("references") or ()] or None,
                    "claims": [{"id": c.item.record_id, "statement": records.statement_of(c.item.record),
                                "status": note_claim_status(c.item.record, note)}
                               for c in citing(rows.values(), rid)] or None}
            pending.append((REVIEW_ORDER.index("inbox"), rid, rid, {k: v for k, v in item.items() if v is not None}))
    if "feedback" in wanted:
        rows = _Snapshot(memory).rows
        latest = memory.journal.latest(memory.store, (*USE_KINDS, *DISTRUST_KINDS, REVIEWED))
        for rid, (kind, at, by) in latest.items():
            flagged = rows.get(rid)
            if kind not in DISTRUST_KINDS or flagged is None or rid in memory.suppressed or \
                    deployment.of(flagged.item.record) not in labels:
                continue
            record = flagged.item.record
            item = {"id": rid, "kind": "feedback", "signal": kind, "client": by,
                    "statement": records.statement_of(record), "rev": content_rev(approvable_text(record)),
                    "notes": memory.journal.notes_for(memory.store, rid),
                    "verdicts": list(VERDICTS["feedback"]) if may_judge else []}
            pending.append((REVIEW_ORDER.index("feedback"), f"{at:020.6f}", rid,
                            {k: v for k, v in item.items() if v not in (None, "", [])} | {"verdicts": item["verdicts"]}))
    pending.sort(key=lambda p: p[:3])
    return {"items": [p[3] for p in pending[:limit]], "remaining": max(len(pending) - limit, 0)}


def conflict_rev(conflict: Any) -> str:
    """A conflict's revision: the field's three values, so any change to either side makes a verdict stale."""
    return content_rev(json.dumps([conflict.record_id, conflict.field, conflict.base, conflict.user, conflict.ours],
                                  sort_keys=True, default=str))


def session_changes(memory: Memory, handle: str) -> dict[str, Any]:
    """Everything one session changed, by its handle. Nothing yet: changesets arrive with the write path."""
    by_client(memory, handle)
    return {"handle": handle, "changes": [],
            "message": "This session changed nothing: writes and their changesets arrive in Phase 2."}

