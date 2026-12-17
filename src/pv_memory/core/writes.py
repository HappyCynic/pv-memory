# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The write path inside a tool call (design: Write path, steps 1-5).

Each item goes through the write gate in the rules engine, is routed, canonicalized, and lands in the write-ahead
log; the same records are then put in the index marked pending_commit, so every client's next call sees them
within its read scope. Nothing here writes a store: the flusher in the scheduler does (jobs/flusher.py).
"""
from __future__ import annotations

import secrets
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import cache
from typing import Any

from jsonschema import Draft202012Validator

from pv_memory.core import canonical, identity, indexing, patterns, recall, records
from pv_memory.core.authority import hint
from pv_memory.core.conflicts import set_fields
from pv_memory.core.contract import load_contract
from pv_memory.core.labels import Labels, client_default
from pv_memory.core.recall import PENDING_COMMIT, Memory, Refused
from pv_memory.core.routing import Route, Routed, needs, route
from pv_memory.core.rules import Check, Outcome, Refusal, draft_engine, episode_engine, write_engine
from pv_memory.core.scrubber import find_secrets
from pv_memory.core.types import MemoryType
from pv_memory.storage.index import Index
from pv_memory.storage.port import record_id_of
from pv_memory.storage.wal import OPEN, Op, Wal, default_location

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
# Quarantine source kinds are the record schema's; the contract's names use underscores.
_QUARANTINE_SOURCE = {"email": "email", "web": "web", "document": "document", "social": "social",
                      "other_person": "other-person", "tool_output": "tool-output"}
REMEMBER = "memory_remember"


def new_id(prefix: str, now: float | None = None) -> str:
    """`<prefix>-<ULID>`: 48 bits of milliseconds and 80 random bits in Crockford base32, sortable by time."""
    value = (int((time.time() if now is None else now) * 1000) << 80) | secrets.randbits(80)
    return f"{prefix}-" + "".join(_CROCKFORD[(value >> (5 * i)) & 31] for i in reversed(range(26)))


def scope_name(client: str) -> str:
    return f"sc-{client}"


def wal_of(memory: Memory) -> Wal:
    if memory.wal is None:
        raise RuntimeError("this memory has no write-ahead log; writes are not enabled")
    return memory.wal


@cache
def _claim_validator() -> Draft202012Validator:
    tool = next(t for t in load_contract("v1")["tools"] if t["name"] == REMEMBER)
    return Draft202012Validator(tool["inputSchema"]["properties"]["claims"]["items"])


@dataclass(frozen=True)
class Written:
    """What one item became: its receipt entry, and the operations to log (none for a refusal or a hint)."""

    receipt: dict[str, Any]
    ops: tuple[Op, ...] = ()


def _known_attachments(memory: Memory, ids: Sequence[str]) -> frozenset[str]:
    return frozenset(i for i in ids if (row := memory.index.get(memory.store, i)) is not None
                     and row.item.record_type == "attachment")


def _schema_errors(claim: Mapping[str, Any], keyed: bool, labels: Labels) -> list[str]:
    errors = [f"{'/'.join(str(p) for p in e.absolute_path) or 'claim'}: {e.message}"
              for e in _claim_validator().iter_errors(claim)]
    if keyed and any(claim.get(f) in (None, "") for f in ("subject", "predicate", "value")):
        errors.append("a claim stored as the user's fact needs subject, predicate and value")
    label = claim.get("sensitivity")
    if label is not None and not labels.defines(str(label)):
        errors.append(f"sensitivity {label!r} is not a label this deployment defines")
    return errors


def _secret_kinds(claim: Mapping[str, Any]) -> list[str]:
    texts = [str(claim[f]) for f in ("statement", "user_quote", "subject", "predicate", "value", "override_reason")
             if claim.get(f) not in (None, "")]
    texts += [str(r.get(f) or "") for r in claim.get("references") or () if isinstance(r, Mapping)
              for f in ("label", "external_id")]
    return sorted({f.kind for t in texts for f in find_secrets(t)})


def _reference_context(memory: Memory, item: Mapping[str, Any], client: str) -> dict[str, Any]:
    """The references_allowed check's context: the domains an item cites, and the client's domains that store
    references."""
    return {"references": [str(r.get("domain")) for r in item.get("references") or () if isinstance(r, Mapping)],
            "reference_domains": tuple(d.name for d in memory.registry().for_client(client).domains
                                       if d.stores_references)}


def _context(memory: Memory, claim: Mapping[str, Any], scope: Mapping[str, Any], client: str) -> dict[str, Any]:
    write_mode, pin = str(scope.get("write_mode")), bool(claim.get("pin_request"))
    source = claim.get("source_kind")
    keyed = source in ("user_stated", "user_inbox", "client_inferred") and not pin and write_mode != "quarantine"
    predicate = canonical.predicate_key(str(claim["predicate"])) if claim.get("predicate") else None
    text = " ".join(str(claim.get(f) or "") for f in ("statement", "value"))
    notes = quoting_notes(memory, claim.get("user_quote"), scope) if source == "user_inbox" else ()
    return {
        "schema_errors": _schema_errors(claim, keyed, memory.labels()),
        "secret_kinds": _secret_kinds(claim),
        "predicate": predicate, "blocked_predicates": memory.registry().blocked_predicates,
        "write_mode": write_mode, "may_write": tuple(scope.get("may_write") or ()), "needs": needs(write_mode, pin),
        "source_kind": source, "user_quote": claim.get("user_quote"),
        "pattern_families": [h.family for h in patterns.detect(text)],
        "attachments": list(claim.get("attachments") or ()),
        "known_attachments": _known_attachments(memory, list(claim.get("attachments") or ())),
        "inbox_quote_found": bool(notes), "inbox_notes": notes,
        "inbox_drafted_only": bool(notes) and all(n.item.record.get("drafted_by") for n in notes),
        **_reference_context(memory, claim, client),
    }


def quoting_notes(memory: Memory, quote: Any, scope: Mapping[str, Any]) -> tuple[Any, ...]:
    """The inbox notes not yet settled, within the writer's read labels, that hold this quote (trimmed)."""
    words = str(quote or "").strip()
    if not words:
        return ()
    labels, readable = memory.labels(), set(scope.get("read_labels") or ())
    return tuple(row for row in memory.index.rows(memory.store)
                 if row.item.record_type == "inbox_note" and row.item.record.get("ingested") is not True
                 and labels.of(row.item.record) in readable and words in str(row.item.record.get("body") or ""))


def _refusal(routed: Routed, client: str, scope: Mapping[str, Any], ctx: Mapping[str, Any]) -> Refusal:
    check, reason = routed.check, routed.reason
    may_write = tuple(scope.get("may_write") or ())
    if check is Check.INBOX_QUOTE_FOUND:
        return Refusal(rule=check.value, message="A user_inbox item must quote the user's own words from a pending "
                       "inbox note this client can read; this quote is in none.", allowed=("memory_review",),
                       instruction="Call memory_review with kinds [\"inbox\"] and quote the note's own words "
                       "exactly. Do not label your own inferences as inbox content.")
    if check is Check.SCOPE_ALLOWS and reason == "read-only":
        return Refusal(rule=check.value, message=f"{client} is read-only here: its scope's write mode is none.",
                       allowed=("memory_recall", "memory_search", "memory_context"),
                       instruction="Do not write to memory from this client. End your reply with a \"Memory "
                                   "candidates\" block quoting the user's words, as your instructions say, and tell "
                                   "the user. Do not work around this limit with other tools.")
    if check is Check.SCOPE_ALLOWS:
        return Refusal(rule=check.value, message=f"{client}'s scope does not allow writing {ctx['needs']}; it may "
                       f"write: {', '.join(may_write) or 'nothing'}.", allowed=may_write,
                       instruction="Report this limit to the user. Do not work around it with other tools or "
                                   "another client's name.")
    if check is Check.NO_SECRET:
        return Refusal(rule=check.value, message=f"The item holds a secret ({reason}); secrets are never stored.",
                       allowed=("memory_remember without the secret",))
    if check is Check.HAS_USER_QUOTE:
        return Refusal(rule=check.value, message="Only the user's own words are stored as their facts: this item "
                       "has no verbatim user_quote.",
                       allowed=("memory_remember with the user's exact words in user_quote",
                                "memory_remember with override_reason, which holds it for the user's ratification"))
    if check is Check.REFERENCES_ALLOWED:
        return _references_refusal(client, reason, ctx)
    if check is Check.ATTACHMENTS_EXIST:
        return Refusal(rule=check.value, message=f"No attachment record holds these ids: {reason}.",
                       allowed=("memory_remember citing ids of existing attachments",))
    return Refusal(rule=(check or Check.SCHEMA_VALID).value, message=f"The item does not fit the contract: {reason}.",
                   allowed=("memory_remember with a claim that fits the tool's input schema",))


def _references_refusal(client: str, reason: str, ctx: Mapping[str, Any]) -> Refusal:
    domains = tuple(ctx.get("reference_domains") or ())
    if reason == "scope":
        message = f"{client}'s scope does not allow references; it may write: {', '.join(ctx.get('may_write') or ()) or 'nothing'}."
        allowed: tuple[str, ...] = ("the same item without references",)
    else:
        message = (f"{client} may not cite references to {reason}. It may cite references to: "
                   f"{', '.join(domains) or 'no domain'}.")
        allowed = domains
    return Refusal(rule=Check.REFERENCES_ALLOWED.value, message=message, allowed=allowed,
                   instruction="Cite only the domains listed, or leave the reference out and tell the user. Do not "
                               "work around this limit with another domain's name.")


def _authority(memory: Memory, predicate: str | None, client: str, may_reference: bool = False) -> dict[str, Any]:
    """Not stored, with a hint for each of the client's domains that master the predicate; when none of them do,
    for each domain that does (the predicate is never stored, whoever writes it). A client that may write
    references is told it may cite the master's record instead."""
    registry = memory.registry()
    blocking = [d for d in registry.for_client(client).domains if predicate in d.blocked_predicates] or \
        [d for d in registry.domains if predicate in d.blocked_predicates]
    hints = [hint(d, may_reference and d.serves(client)).to_dict() for d in blocking]
    out: dict[str, Any] = {"stored": False, "authority": hints[0]}
    if len(hints) > 1:
        out["authorities"] = hints
    return out


def entity_aliases(rows: Iterable[Any]) -> dict[str, str]:
    """The alias map of the entity records among these index rows."""
    return canonical.alias_map(row.item.record for row in rows if row.item.record_type == "entity")


def _candidates(rows: Mapping[str, Any]) -> canonical.Candidates:
    entities: set[str] = {rid for rid, row in rows.items() if row.item.record_type == "entity"}
    predicates: dict[str, str] = {}
    for row in rows.values():
        record = row.item.record
        if records.memory_type_of(record) is MemoryType.SEMANTIC and not recall.held(record):
            if record.get("subject"):
                entities.add(str(record["subject"]))
            if record.get("predicate"):
                predicates.setdefault(str(record["predicate"]), str(record.get("cardinality") or "many"))
    return canonical.Candidates(frozenset(entities), predicates)


def _current(memory: Memory, subject: str, predicate: str, at: date) -> list[Any]:
    """Current, non-held claims with this key, as recall resolves them now: a claim written under an alias of the
    subject's entity counts as the entity's."""
    snapshot = recall._Snapshot(memory)
    entity = snapshot.aliases.get(subject, subject)
    out = []
    for rid, row in snapshot.rows.items():
        record = row.item.record
        if (records.memory_type_of(record) is MemoryType.SEMANTIC and not recall.held(record)
                and snapshot.aliases.get(str(record.get("subject")), record.get("subject")) == entity
                and record.get("predicate") == predicate and not record.get("merged_into")):
            start, end = snapshot.windows.get(rid, (None, None))
            if (start is None or start <= at) and (end is None or end > at):
                out.append(row)
    return out


class _Call:
    """One write call: who makes it, under which scope and refs, and when."""

    def __init__(self, memory: Memory, client: str, refs: tuple[str, ...], now: datetime):
        self.memory, self.client, self.refs, self.now = memory, client, refs, now
        self.at = now.timestamp()
        self.cited: set[str] = set()  # inbox notes this call already marked
        self._references: dict[tuple[str, str], str] | None = None  # (domain, external id) -> ref id, readable
        self.asked: set[tuple[str, str]] = set()  # (alias, entity) pairs this call filed a question for

    def alias_question(self, rows: Mapping[str, Any], alias: str, alias_name: str, entity: str, claim_id: str,
                       label: str) -> Op | None:
        """An alias proposal for a near-miss name, unless the user is already asked, or said no, about the pair."""
        pair = (alias, entity)
        if pair in self.asked or any(
                row.item.record_type == "alias_proposal" and row.item.record.get("review") in ("pending", "reject")
                and (row.item.record.get("alias"), row.item.record.get("entity")) == pair for row in rows.values()):
            return None
        self.asked.add(pair)
        return self.op("alias_proposal", {
            "id": new_id("als", self.at), "type": "alias_proposal", "alias": alias, "alias_name": alias_name,
            "entity": entity, "claim": claim_id, "requested_by": self.client, "requested_at": self.now.isoformat(),
            "review": "pending", "sensitivity": label})

    def references(self, cited: Sequence[Mapping[str, Any]], label: str) -> tuple[list[str], list[Op]]:
        """Reference ids for cited master records: a Reference this client can read with the same domain and
        external id, else a new one with the item's label. Returns the ids, in order, and the creates to log."""
        if self._references is None:
            labels, read_labels = self.memory.labels(), self.memory.read_labels(self.client)
            self._references = {}
            for row in self.memory.index.rows(self.memory.store):
                found = row.item.record
                if row.item.record_type == "reference" and labels.of(found) in read_labels:
                    self._references.setdefault((str(found.get("domain")), str(found.get("external_id"))),
                                                row.item.record_id)
        domains = {d.name: d for d in self.memory.registry().domains}
        ids: list[str] = []
        ops: list[Op] = []
        for item in cited:
            key = (str(item["domain"]), str(item["external_id"]))
            if key not in self._references:
                domain = domains[key[0]]
                record: dict[str, Any] = {
                    "id": new_id("ref", self.at), "type": "reference", "domain": domain.name,
                    "authority": domain.master, "external_id": key[1], "label": str(item["label"]), "status": "ok",
                    "sensitivity": label}
                if domain.gist_ttl_days is not None:
                    record["gist_ttl_days"] = domain.gist_ttl_days
                ops.append(self.op("reference", record))
                self._references[key] = record["id"]  # this call made it, so its later items reuse it
            ref_id = self._references[key]
            if ref_id not in ids:
                ids.append(ref_id)
        return ids, ops

    def op(self, kind: str, record: Mapping[str, Any], *, store: str | None = None,
           fields: tuple[str, ...] | None = None, base: Any = None) -> Op:
        return Op(new_id("wal", self.at), kind, store or self.memory.store, str(record_id_of(record)), dict(record),
                  self.client, scope_name(self.client), self.refs, created_at=self.at, fields=fields,
                  base_rev=base.item.revision if base is not None else None,
                  base_record=dict(base.item.record) if base is not None else None)


def _label(claim: Mapping[str, Any], memory: Memory, client: str) -> str:
    """A written item's label: the one the client gave, else the client's own default, else the deployment's."""
    return str(claim.get("sensitivity") or client_default(memory.config("scopes"), client))


def _quarantine(call: _Call, claim: Mapping[str, Any], routed: Routed, policies: Mapping[str, Any]) -> Written:
    ttl = int(((policies.get("types") or {}).get("quarantine") or {}).get("ttl_days") or 14)
    source = _QUARANTINE_SOURCE.get(str(claim.get("source_kind")), "low-trust-client")
    record: dict[str, Any] = {
        "id": new_id("qua", call.at), "type": "quarantine", "statement": claim["statement"], "source_kind": source,
        "expires_at": (call.now.date() + timedelta(days=ttl)).isoformat(), "review": "pending",
        "source_client": call.client, "recorded_at": call.now.isoformat(), "sensitivity": _label(claim, call.memory, call.client)}
    if routed.check is Check.NO_INSTRUCTION_PATTERN:
        record.update(flag="instruction_pattern", family=routed.reason.split(", ")[0])
    if claim.get("subject") and claim.get("predicate") and claim.get("value") not in (None, ""):
        record.update(subject=canonical.entity_id(str(claim["subject"])),
                      predicate=canonical.predicate_key(str(claim["predicate"])), value=claim["value"])
    if claim.get("attachments"):
        record["attachments"] = list(claim["attachments"])
    ref_ids, ref_ops = call.references(claim.get("references") or (), record["sensitivity"])
    if ref_ids:
        record["references"] = ref_ids
    entry = {"route": Route.QUARANTINE.value, "id": record["id"], "type": "quarantine", "status": PENDING_COMMIT}
    if "flag" in record:
        entry.update(flag=record["flag"], family=record["family"])
    if ref_ids:
        entry["references"] = ref_ids
    return Written(entry, (*ref_ops, call.op("remember", record)))


def _pin_request(call: _Call, claim: Mapping[str, Any]) -> Written:
    record = {"id": new_id("prq", call.at), "type": "pin_request", "statement": claim["statement"],
              "user_quote": claim["user_quote"], "requested_by": call.client, "requested_at": call.now.isoformat(),
              "review": "pending", "sensitivity": _label(claim, call.memory, call.client)}
    ref_ids, ref_ops = call.references(claim.get("references") or (), record["sensitivity"])
    entry = {"route": Route.PIN_REQUEST.value, "id": record["id"], "type": "pin_request", "status": PENDING_COMMIT,
             "message": "Filed for the user's review; nothing is pinned until the user approves it in memory_review."}
    if ref_ids:
        record["references"] = entry["references"] = ref_ids
    return Written(entry, (*ref_ops, call.op("pin_request", record)))


def _claim(call: _Call, claim: Mapping[str, Any], routed: Routed, rows: Mapping[str, Any],
           notes: Sequence[Any] = ()) -> Written:
    memory = call.memory
    key = canonical.canonicalize(str(claim["subject"]), str(claim["predicate"]), str(claim["statement"]),
                                 claim.get("cardinality"), _candidates(rows), memory.canonicalizer,
                                 entity_aliases(rows.values()))
    valid_from = date.fromisoformat(claim["valid_from"]) if claim.get("valid_from") else call.now.date()
    held = routed.route is Route.HELD
    current = [] if held else _current(memory, key.subject, key.predicate, valid_from)
    if not held:
        for row in current:
            if canonical.value_key(row.item.record.get("value")) == canonical.value_key(claim["value"]):
                memory.journal.record(memory.store, [row.item.record_id], "corroborated", call.at, call.client)
                return Written({"route": "corroboration", "id": row.item.record_id, "corroborated": True,
                                "status": "recorded",
                                "message": "This matches a current claim; it was recorded as a corroboration."})
    inferred = claim.get("source_kind") == "client_inferred"
    record: dict[str, Any] = {
        "id": new_id("clm", call.at), "type": "semantic", "subject": key.subject, "predicate": key.predicate,
        "cardinality": key.cardinality, "value": claim["value"], "statement": claim["statement"],
        "attribution": "derived" if inferred else "user-stated", "source_client": call.client,
        "trust": "client-inferred" if inferred else "first-party", "valid_from": valid_from.isoformat(),
        "recorded_at": call.now.isoformat(), "sensitivity": _label(claim, call.memory, call.client)}
    drafted = routed.check is Check.USER_AUTHORED
    if drafted:  # a client's words the user has not approved yet: held for the note's verdict
        record.update(attribution="derived", trust="client-inferred", note_quote=claim["user_quote"])
    elif claim.get("user_quote"):
        record["user_quote"] = claim["user_quote"]
    if notes:  # lineage: the inbox notes the quote came from
        record["evidence"] = [*(claim.get("evidence") or ()), *(n.item.record_id for n in notes)]
    if claim.get("attachments"):
        record["attachments"] = list(claim["attachments"])
    ref_ids, ops = call.references(claim.get("references") or (), record["sensitivity"])
    for note in notes:  # a claim recorded from a note cites what the note cites
        ref_ids += [r for r in note.item.record.get("references") or () if r not in ref_ids]
    if ref_ids:
        record["references"] = ref_ids
    if held:
        record["ratification"] = "pending"
        if not drafted:
            record["override_reason"] = claim.get("override_reason") or ""
    ops.append(call.op("remember", record))
    for note in notes:  # the first claim citing a note marks it, which pins its id in the store
        if "ingested" not in note.item.record and note.item.record_id not in call.cited:
            call.cited.add(note.item.record_id)
            ops.append(call.op("cite", set_fields(note.item.record, {"ingested": False}), fields=("ingested",),
                               base=note))
    superseded = []
    if key.cardinality == "one":
        for row in current:
            old = row.item.record
            old_from = records.as_date(old.get("valid_from"))
            if old_from is not None and old_from <= valid_from:
                edited = {**old, "superseded_by": record["id"], "valid_to": valid_from.isoformat()}
                ops.append(call.op("supersede", edited, fields=("superseded_by", "valid_to"), base=row))
                superseded.append(row.item.record_id)
    entry: dict[str, Any] = {"route": routed.route.value, "id": record["id"], "type": "semantic",
                             "trust": record["trust"], "status": PENDING_COMMIT}
    if superseded:
        entry["superseded"] = superseded
    if ref_ids:
        entry["references"] = ref_ids
    if key.proposed and (question := call.alias_question(rows, key.subject, str(claim["subject"]), key.proposed,
                                                         record["id"], record["sensitivity"])) is not None:
        ops.append(question)
        entry["alias_proposal"] = question.record_id
    if key.proposed:
        entry["alias_message"] = (f"Stored under {key.subject}. It may be the same as {key.proposed}; the user is asked "
                                  "in memory_review, and nothing is merged until they approve.")
    if drafted:
        entry["message"] = ("Held until the user approves the drafted note it quotes; it is not recalled before "
                            "then. Ask for the note's verdict in memory_review.")
    elif held:
        entry["message"] = "Held for the user's ratification; it is not recalled until the user ratifies it."
    return Written(entry, tuple(ops))


def overlay(index: Index, ops: Sequence[Op]) -> None:
    """Put logged operations' records in the index, marked pending_commit."""
    for op in ops:
        if op.kind == "config":  # a configuration change is live on the next call
            index.put_config(op.store, str(op.record["config"]), dict(op.record["data"]))
            continue
        indexing.index_record(index, op.store, op.record, f"pending:{op.op_id}", PENDING_COMMIT)


def reapply(index: Index, wal: Wal | None) -> int:
    """Re-apply pending and held operations to the index, after startup or an index rebuild, so a rebuild never
    hides a write that has not reached its store yet."""
    if wal is None:
        return 0
    ops = wal.ops(OPEN)
    overlay(index, ops)
    return len(ops)


def remember(memory: Memory, *, client: str, client_ref: str, claims: Sequence[Mapping[str, Any]],
             handle: str | None = None, now: datetime | None = None) -> dict[str, Any]:
    """memory_remember: each claim through the gate, routed, canonicalized, logged and indexed. A repeated
    client_ref returns the first receipt and stores nothing new."""
    wal, now = wal_of(memory), now or datetime.now(UTC)
    if (earlier := wal.receipt(client, REMEMBER, client_ref)) is not None:
        return earlier
    scope = identity.scope_of(memory.config("scopes"), client)
    call = _Call(memory, client, (handle,) if handle else (client_ref,), now)
    engine, gate = write_engine()
    policies, rows = memory.config("policies"), {r.item.record_id: r for r in memory.index.rows(memory.store)}
    written: list[Written] = []
    for index, claim in enumerate(claims):
        ctx = _context(memory, claim, scope, client)
        decision = engine.evaluate(gate, ctx, override_reason=claim.get("override_reason"))
        routed = route(decision, write_mode=str(scope.get("write_mode")), pin_request=bool(claim.get("pin_request")))
        if routed.route is Route.REFUSED:
            done = Written(_refusal(routed, client, scope, ctx).to_dict())
        elif routed.route is Route.AUTHORITY:
            done = Written(_authority(memory, ctx["predicate"], client, "reference" in ctx["may_write"]))
        elif routed.route is Route.QUARANTINE:
            done = _quarantine(call, claim, routed, policies)
        elif routed.route is Route.PIN_REQUEST:
            done = _pin_request(call, claim)
        else:
            done = _claim(call, claim, routed, rows, ctx["inbox_notes"])
        written.append(Written({"index": index, **done.receipt}, done.ops))
    ops = [op for w in written for op in w.ops]
    receipt = {"client_ref": client_ref, "items": [w.receipt for w in written]}
    if ops:
        wal.append(ops, (client, REMEMBER, client_ref, receipt), at=call.at)  # the log first, then the index
        overlay(memory.index, ops)
    return receipt


DRAFT = "memory_draft_note"


@cache
def _draft_validator() -> Draft202012Validator:
    tool = next(t for t in load_contract("v1")["tools"] if t["name"] == DRAFT)
    return Draft202012Validator(tool["inputSchema"])


def draft_note(memory: Memory, *, client: str, client_ref: str, body: str, source_kind: str,
               about: str | None = None, sensitivity: str | None = None, handle: str | None = None,
               references: Sequence[Mapping[str, Any]] = (), now: datetime | None = None) -> dict[str, Any]:
    """memory_draft_note: a client files candidate facts as one inbox note marked `drafted_by`, for the user to
    edit and settle. No claim is created; claims recorded from the note are held until the user approves it."""
    wal, now = wal_of(memory), now or datetime.now(UTC)
    if (earlier := wal.receipt(client, DRAFT, client_ref)) is not None:
        return earlier
    scope = identity.scope_of(memory.config("scopes"), client)
    args = {"client": client, "client_ref": client_ref, "body": body, "source_kind": source_kind,
            **({"about": about} if about is not None else {}),
            **({"sensitivity": sensitivity} if sensitivity is not None else {}),
            **({"references": [dict(r) for r in references]} if references else {})}
    label = sensitivity or client_default(memory.config("scopes"), client)
    errors = [f"{'/'.join(str(p) for p in e.absolute_path) or 'input'}: {e.message}"
              for e in _draft_validator().iter_errors(args)]
    if not memory.labels().defines(label):
        errors.append(f"sensitivity {label!r} is not a label this deployment defines")
    elif label not in (scope.get("read_labels") or ()):
        errors.append(f"sensitivity {label!r} is not a label {client} reads")
    ctx = {"schema_errors": errors,
           "secret_kinds": _secret_kinds({"statement": body, "subject": about, "references": references}),
           "write_mode": str(scope.get("write_mode")), "may_write": tuple(scope.get("may_write") or ()),
           "needs": "inbox_draft", **_reference_context(memory, args, client)}
    engine, gate = draft_engine()
    decision = engine.evaluate(gate, ctx)
    if (blocked := next((r for r in decision.results if r.outcome is Outcome.BLOCK), None)) is not None:
        allowed = tuple(scope.get("may_write") or ())
        if blocked.check is Check.SCOPE_ALLOWS:
            refusal = Refusal(rule=blocked.check.value, message=f"{client}'s scope does not allow drafting inbox "
                              f"notes; it may write: {', '.join(allowed) or 'nothing'}.", allowed=allowed,
                              instruction="Show the user the candidate facts instead, and tell them this client may "
                                          "not draft notes. Do not work around this limit.")
        elif blocked.check is Check.REFERENCES_ALLOWED:
            refusal = _references_refusal(client, blocked.reason, ctx)
        elif blocked.check is Check.NO_SECRET:
            refusal = Refusal(rule=blocked.check.value, message=f"The draft holds a secret ({blocked.reason}); "
                              "secrets are never stored.", allowed=("memory_draft_note without the secret",))
        else:
            refusal = Refusal(rule=blocked.check.value, message=f"The draft does not fit the contract: "
                              f"{blocked.reason}.", allowed=("memory_draft_note with input that fits its schema",))
        return refusal.to_dict()
    record: dict[str, Any] = {"id": "inb-" + secrets.token_hex(8), "type": "inbox_note", "drafted_by": client,
                              "source_kind": source_kind, "about": about, "sensitivity": label,
                              "body": body if body.endswith("\n") else body + "\n"}
    record = {k: v for k, v in record.items() if v is not None}
    call = _Call(memory, client, (handle,) if handle else (client_ref,), now)
    ref_ids, ops = call.references(references, label)
    if ref_ids:
        record["references"] = ref_ids
    ops.append(call.op("draft", record))
    receipt = {"client_ref": client_ref, "id": record["id"], "type": "inbox_note", "status": PENDING_COMMIT,
               "message": "Filed in the user's inbox for review. Record its lines with memory_remember (source_kind "
                          "user_inbox, quoting the note); they are held until the user approves the note, and "
                          "cite what the note cites."}
    if ref_ids:
        receipt["references"] = ref_ids
    wal.append(ops, (client, DRAFT, client_ref, receipt), at=call.at)
    overlay(memory.index, ops)
    return receipt


SUPERSEDE = "memory_supersede"


def supersede(memory: Memory, *, client: str, old_id: str, value: Any, user_quote: str, handle: str,
              valid_from: str | None = None, reason: str | None = None, statement: str | None = None,
              now: datetime | None = None) -> dict[str, Any]:
    """memory_supersede: the user corrects a claim. A new claim with the same subject and predicate and the new
    value goes through the write gate as the user's statement; the old claim is closed by it and kept as history,
    its value unchanged. The client's `statement`, when given, is the new claim's sentence; else one is built from
    the old statement."""
    now = now or datetime.now(UTC)
    old = recall.get(memory, old_id, client=client, now=now)
    row = memory.index.get(memory.store, old_id)
    if not old["found"] or row is None or records.memory_type_of(row.item.record) is not MemoryType.SEMANTIC:
        return Refusal(rule="not_found", message=f"No claim {old_id} is available to {client} to supersede.",
                       allowed=("memory_recall", "memory_get"),
                       instruction="Recall the claim first and pass its id. Do not work around this limit.").to_dict()
    record = row.item.record
    before = str(record.get("value"))
    if not (statement or "").strip():
        statement = str(record.get("statement") or "")
        statement = statement.replace(before, str(value)) if before and before in statement else \
            f"{record.get('subject')} {str(record.get('predicate')).replace('_', ' ')} {value}"
    claim = {"statement": statement, "subject": record.get("subject"), "predicate": record.get("predicate"),
             "value": value, "cardinality": "one", "source_kind": "user_stated", "user_quote": user_quote,
             "sensitivity": record.get("sensitivity") or memory.labels().default}
    if valid_from:
        claim["valid_from"] = valid_from
    ref = f"supersede:{old_id}:{canonical.value_key(value)}"
    receipt = remember(memory, client=client, client_ref=ref, claims=[claim], handle=handle, now=now)
    item = receipt["items"][0]
    if item.get("route") == Route.SEMANTIC.value and old_id not in item.get("superseded", []):
        # An explicit correction closes the old claim even when its window would not: the user said it changed.
        start = claim.get("valid_from") or now.date().isoformat()
        edited = {**record, "superseded_by": item["id"], "valid_to": start}
        op = _Call(memory, client, (handle,), now).op("supersede", edited, fields=("superseded_by", "valid_to"),
                                                       base=row)
        wal_of(memory).append([op], at=now.timestamp())
        overlay(memory.index, [op])
        item["superseded"] = [*item.get("superseded", []), old_id]
    if reason:
        item["reason"] = reason
    return {"old_id": old_id, **item}


EPISODE = "memory_log_episode"
_EPISODE_LISTS = ("quotes", "decisions", "conditions", "corrections")


def log_episode(memory: Memory, *, client: str, handle: str, summary: str, client_ref: str | None = None,
                topic: str | None = None, quotes: Sequence[str] = (), decisions: Sequence[str] = (),
                conditions: Sequence[str] = (), corrections: Sequence[str] = (), claim_ids: Sequence[str] = (),
                retention: str | None = None, attachments: Sequence[str] = (),
                now: datetime | None = None) -> dict[str, Any]:
    """memory_log_episode: one entry for the client's episode log of the day, appended at the next flush and never
    edited afterwards. Cited claims count as used."""
    wal, now = wal_of(memory), now or datetime.now(UTC)
    if client_ref and (earlier := wal.receipt(client, EPISODE, client_ref)) is not None:
        return earlier
    scope = identity.scope_of(memory.config("scopes"), client)
    texts = [summary, topic or "", *quotes, *decisions, *conditions, *corrections]
    ctx = {"schema_errors": [] if summary.strip() else ["summary: an episode needs a summary"],
           "secret_kinds": sorted({f.kind for t in texts for f in find_secrets(t)}),
           "write_mode": str(scope.get("write_mode")), "may_write": tuple(scope.get("may_write") or ()),
           "needs": "episodic", "attachments": list(attachments),
           "known_attachments": _known_attachments(memory, list(attachments))}
    engine, gate = episode_engine()
    decision = engine.evaluate(gate, ctx)
    if not decision.allowed:
        blocked = next(r for r in decision.results if r.outcome.value == "block")
        return _refusal(Routed(Route.REFUSED, blocked.check, blocked.reason), client, scope, ctx).to_dict()
    call = _Call(memory, client, (handle,), now)
    block_id = new_id("ep", call.at).lower()
    entry: dict[str, Any] = {"block_id": block_id, "time": now.strftime("%H:%M"), "topic": topic or "",
                             "summary": summary}
    for name, values in zip(_EPISODE_LISTS, (quotes, decisions, conditions, corrections), strict=True):
        if values:
            entry[name] = list(values)
    if claim_ids:
        entry["claims"] = list(claim_ids)
    if attachments:
        entry["attachments"] = list(attachments)
    log = {"type": "episode-log", "date": now.date().isoformat(), "client": client,
           "retention": retention or "standard"}
    op = Op(new_id("wal", call.at), "episode", memory.episodes_store, block_id, {"log": log, "entry": entry},
            client, scope_name(client), call.refs, created_at=call.at)
    receipt = {"client_ref": client_ref, "id": block_id, "type": "episode", "status": PENDING_COMMIT,
               "message": "Appended to today's episode log at the next flush; episodes are never edited."}
    wal.append([op], (client, EPISODE, client_ref, receipt) if client_ref else None, at=call.at)
    if claim_ids:
        recall.cite(memory, list(claim_ids), client=client, now=now)
    return receipt


def feedback(memory: Memory, *, client: str, ids: Sequence[str], signal: str, note: str | None = None,
             now: datetime | None = None) -> dict[str, Any]:
    """memory_feedback: journal events, as recall's access events are. Used and confirmed count as uses;
    contradicted and wrong add distrust and put the record in the review queue. Nothing reaches a store."""
    now = now or datetime.now(UTC)
    identity.scope_of(memory.config("scopes"), client)
    known = [i for i in ids if memory.index.get(memory.store, i) is not None]
    unknown = [i for i in ids if i not in known]
    recall.feedback(memory, known, signal, client=client, now=now)
    if note and known:
        memory.journal.note(memory.store, known, signal, now.timestamp(), client, note)
    review = signal in recall.DISTRUST_KINDS
    out: dict[str, Any] = {"recorded": known, "signal": signal}
    if unknown:
        out["unknown"] = unknown
    if review:
        out["message"] = "Recorded, and added to the user's review queue."
    return out


def checkpoint_ttl_hours(policies: Mapping[str, Any]) -> float:
    working = (policies.get("types") or {}).get("working") or {}
    return float(working.get("ttl_hours") or 72)


def checkpoint(memory: Memory, *, client: str, handle: str, action: str, task: str | None = None,
               state: str | None = None, now: datetime | None = None) -> dict[str, Any]:
    """memory_checkpoint: save a task's state for another client to continue, or read open handoffs. Kept on the
    server only (working memory), for the working type's TTL (72 hours), and never written to a store."""
    now = now or datetime.now(UTC)
    scope = identity.scope_of(memory.config("scopes"), client)
    ttl = checkpoint_ttl_hours(memory.config("policies"))
    since = now.timestamp() - ttl * 3600
    if action == "read":
        return {"handoffs": memory.journal.checkpoints(since, task)}
    if "working" not in (scope.get("may_write") or ()) or scope.get("write_mode") == "none":
        return Refusal(rule=Check.SCOPE_ALLOWS.value, message=f"{client}'s scope does not allow saving working "
                       "state.", allowed=tuple(scope.get("may_write") or ()),
                       instruction="Report this limit to the user. Do not work around it with other tools.").to_dict()
    if not task or not state:
        return Refusal(rule=Check.SCHEMA_VALID.value, message="Saving a checkpoint needs a task and its state.",
                       allowed=("memory_checkpoint with action save, task and state",)).to_dict()
    if kinds := sorted({f.kind for f in find_secrets(f"{task}\n{state}")}):
        return Refusal(rule=Check.NO_SECRET.value, message=f"The state holds a secret ({', '.join(kinds)}); "
                       "secrets are never stored.", allowed=("memory_checkpoint without the secret",)).to_dict()
    memory.journal.save_checkpoint(task, client, handle, state, now.timestamp())
    return {"task": task, "saved": True, "expires_at": datetime.fromtimestamp(now.timestamp() + ttl * 3600,
                                                                              UTC).isoformat()}


def open_wal() -> Wal:
    """The deployment's write-ahead log: wal.sqlite in PV_MEMORY_DATA_DIR, else memory only."""
    return Wal(default_location())


__all__ = ["Refused", "checkpoint", "feedback", "log_episode", "new_id", "open_wal", "overlay", "reapply", "remember",
           "supersede"]
