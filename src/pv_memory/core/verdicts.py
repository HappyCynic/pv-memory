# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""memory_verdict: the user's explicit verdict on a pending item, written through the same log (design: Write path).

A verdict names the item, the revision the user was shown and the verdict. Core resolves the item, recomputes its
revision and refuses with `stale_revision` when the item changed since it was shown, checks that the client's scope
may record verdicts and that the item allows this verdict, then writes operations to the write-ahead log: approvals
pin to the content the user saw (`approved_rev`), and nothing is inferred from conversation. A skipped item stays
pending.

Kinds and their verdicts (recall.VERDICTS): quarantine items, held inferences (`ratify`), pin requests, skill
proposals and lapsed skills or pins (re-approval), records flagged wrong or contradicted, inbox notes (`approve` or
`reject` marks the note ingested), and conflicts, which use
the tools v1 verdicts: `reject` keeps the user's edit, `approve` applies the pending value, `change` applies the
user's value (decided 2026-12-07).
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from pv_memory.core import identity, recall, records
from pv_memory.core.approvals import ApprovalState, approvable_text, content_rev, inbox_rev, record_approval
from pv_memory.core.conflicts import set_fields
from pv_memory.core.recall import PENDING_COMMIT, Memory
from pv_memory.core.rules import Check, Refusal
from pv_memory.core.types import MemoryType
from pv_memory.core.writes import _Call, new_id, overlay, scope_name, supersede, wal_of
from pv_memory.storage.wal import DROPPED, PENDING, Op

SKIP = "skip"


def _refuse(rule: str, message: str, allowed: tuple[str, ...], instruction: str | None = None) -> dict[str, Any]:
    refusal = Refusal(rule=rule, message=message, allowed=allowed) if instruction is None else \
        Refusal(rule=rule, message=message, allowed=allowed, instruction=instruction)
    return refusal.to_dict()


def _kind(memory: Memory, record: Mapping[str, Any], record_id: str) -> str | None:
    """What kind of pending item a record is, for a verdict."""
    kind = records.memory_type_of(record)
    if record.get("type") == "inbox_note":
        return "inbox" if record.get("ingested") is not True else None
    if record.get("type") == "pin_request":
        return "pin_request" if record.get("review", "pending") == "pending" else None
    if record.get("type") == "alias_proposal":
        return "alias" if record.get("review", "pending") == "pending" else None
    if kind is MemoryType.QUARANTINE:
        return "quarantine" if record.get("review", "pending") == "pending" else None
    if kind is MemoryType.SEMANTIC and record.get("ratification") == "pending":
        return "override"
    if kind is MemoryType.PROCEDURAL:
        status = (record.get("metadata") or {}).get("status")
        if status == "proposed" or (status == "approved" and record_approval(record) is ApprovalState.LAPSED):
            return "skill_proposal"
        return None
    if kind is MemoryType.PINNED:
        return "pinned" if record_approval(record) is not ApprovalState.APPROVED else None
    latest = memory.journal.latest(memory.store, (*recall.USE_KINDS, *recall.DISTRUST_KINDS, recall.REVIEWED))
    if record_id in latest and latest[record_id][0] in recall.DISTRUST_KINDS:
        return "feedback"
    return None


ALLOWED = {**recall.VERDICTS, "pinned": ("approve", "skip"), "conflict": ("approve", "reject", "change", "skip")}


def verdict(memory: Memory, *, client: str, item_id: str, rev: str, verdict: str, change: str | None = None,
            note: str | None = None, handle: str | None = None, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    scopes = memory.config("scopes")
    scope = identity.scope_of(scopes, client)
    if not scope.get("verdicts"):
        judges = tuple(sorted(c for c, s in (scopes.get("clients") or {}).items() if s.get("verdicts")))
        return _refuse(Check.SCOPE_ALLOWS.value, f"{client}'s scope does not allow recording the user's verdicts; "
                       f"these clients may: {', '.join(judges) or 'none'}.", judges,
                       "Ask the user to review memory from one of those clients. Do not work around this limit.")
    call = _Call(memory, client, (handle or f"verdict:{item_id}",), now)
    if item_id.startswith("cfg-"):
        from pv_memory.core import configuration

        return configuration.decide(memory, client=client, proposal_id=item_id, rev=rev, verdict=verdict,
                                    change=change, handle=handle, now=now)
    if item_id.startswith("cfl-"):
        return _conflict(memory, call, item_id, rev, verdict, change)
    row = memory.index.get(memory.store, item_id)
    labels = memory.read_labels(client)
    if row is None or memory.labels().of(row.item.record) not in labels:
        return _refuse("not_found", f"No pending item {item_id} is available to {client}.", ("memory_review",),
                       "Call memory_review for the current items. Do not work around this limit.")
    record = row.item.record
    kind = _kind(memory, record, item_id)
    if kind is None:
        return _refuse("not_pending", f"{item_id} is not waiting for a verdict.", ("memory_review",),
                       "Call memory_review for the items that are. Do not work around this limit.")
    # An inbox note's revision covers its text and the user's fields, so any edit to it after it was shown makes a
    # verdict stale, while the id and `ingested` pv-memory sets do not.
    current = inbox_rev(record) if kind == "inbox" else content_rev(approvable_text(record))
    if rev != current:
        return _refuse(Check.STALE_REVISION.value, f"{item_id} changed since it was shown (current revision "
                       f"{current}); a verdict counts only for the content the user saw.", ("memory_review",),
                       "Show the item to the user again and ask for a new verdict. Never reuse an earlier one.")
    if verdict not in ALLOWED.get(kind, ()):
        return _refuse("verdict_not_allowed", f"A {kind} item takes {', '.join(ALLOWED.get(kind, ()))}, not {verdict}.",
                       tuple(ALLOWED.get(kind, ())))
    if verdict == SKIP:
        return {"id": item_id, "kind": kind, "verdict": SKIP, "status": "pending"}
    ops = _effects(memory, call, kind, verdict, row, rev, change, note)
    if isinstance(ops, dict):
        return ops
    if ops:
        wal_of(memory).append(ops, at=call.at)
        overlay(memory.index, ops)
    created = [op.record_id for op in ops if op.fields is None]
    out: dict[str, Any] = {"id": item_id, "kind": kind, "verdict": verdict, "status": PENDING_COMMIT}
    if created:
        out["created"] = created
    return out


def _edit(call: _Call, row: Any, **fields: Any) -> Op:
    return call.op("verdict", set_fields(row.item.record, fields), fields=tuple(fields), base=row)


def _effects(memory: Memory, call: _Call, kind: str, verdict: str, row: Any, rev: str, change: str | None,
             note: str | None) -> list[Op] | dict[str, Any]:
    record = row.item.record
    today = call.now.date().isoformat()
    if kind == "pin_request":
        if verdict == "reject":
            return [_edit(call, row, review="reject")]
        statement = (change or "").strip() if verdict == "change" else str(record["statement"])
        if not statement:
            return _refuse(Check.SCHEMA_VALID.value, "A change verdict needs the new wording in `change`.",
                           ("memory_verdict with change",))
        pin: dict[str, Any] = {"id": new_id("pin", call.at), "type": "pinned", "statement": statement,
                               "user_quote": record["user_quote"], "pinned_at": today, "approved_by": "user",
                               "sensitivity": record.get("sensitivity") or "personal"}
        pin["approved_rev"] = content_rev(approvable_text(pin))  # pins exactly the wording the user approved
        return [call.op("verdict", pin), _edit(call, row, review="approve", pin=pin["id"])]
    if kind == "quarantine":
        if verdict == "reject":
            return [_edit(call, row, review="reject")]
        claim = {"id": new_id("clm", call.at), "type": "semantic",
                 "subject": record.get("subject") or "user", "predicate": record.get("predicate") or "noted",
                 "cardinality": "one" if record.get("predicate") else "many",
                 "value": record.get("value") if record.get("value") not in (None, "") else record["statement"],
                 "statement": record["statement"], "attribution": "user-stated", "trust": "first-party",
                 "source_client": call.client, "valid_from": today, "recorded_at": call.now.isoformat(),
                 "sensitivity": record.get("sensitivity") or "personal", "verdict_rev": rev}
        if note:
            claim["user_quote"] = note
        return [call.op("verdict", claim), _edit(call, row, review="approve")]
    if kind == "override":
        if verdict == "reject":
            return [_edit(call, row, ratification="rejected")]
        return [_edit(call, row, ratification=None, trust="first-party")]
    if kind == "skill_proposal":
        if verdict == "change":
            return _refuse("verdict_not_allowed", "Edit the skill in your notes app, then approve the new version.",
                           ("memory_verdict with approve",))
        return [_edit(call, row, **{"metadata.status": "approved", "metadata.approved_by": "user",
                                    "metadata.approved_at": call.now.isoformat(), "metadata.approved_rev": rev})]
    if kind == "pinned":
        return [_edit(call, row, approved_by="user", approved_rev=rev)]
    if kind == "inbox":
        return [*_settle_claims(memory, call, row, verdict, rev), _edit(call, row, ingested=True)]
    if kind == "alias":
        if verdict == "reject":  # kept apart, and remembered so the pair is not asked again
            return [_edit(call, row, review="reject")]
        return [*_join(memory, call, record), _edit(call, row, review="approve")]
    if kind == "feedback":
        memory.journal.record(memory.store, [row.item.record_id], recall.REVIEWED, call.at, call.client)
        if verdict == "change":
            if not change:
                return _refuse(Check.SCHEMA_VALID.value, "A change verdict needs the corrected value in `change`.",
                               ("memory_verdict with change",))
            result = supersede(memory, client=call.client, old_id=row.item.record_id, value=change,
                               user_quote=note or change, handle=call.refs[0], now=call.now)
            return [] if result.get("refused") is None else result
        return []
    raise AssertionError(kind)


def _join(memory: Memory, call: _Call, proposal: Mapping[str, Any]) -> list[Op]:
    """An approved alias: the name joins the entity's note (made if missing), then the facts of both names are put
    through the deterministic currency rule as one set. The newer of two claims with the same predicate and value
    is merged into the older; each one-value claim a later one now closes gets `superseded_by` and `valid_to`, as
    any write would set them. Many-value facts stand side by side. No claim's content changes."""
    from pv_memory.core import canonical, supersession

    alias, entity = str(proposal["alias"]), str(proposal["entity"])
    name = str(proposal.get("alias_name") or alias)
    rows = {r.item.record_id: r for r in memory.index.rows(memory.store)}
    ops: list[Op] = []
    hub = rows.get(entity)
    if hub is not None and hub.item.record_type == "entity":
        aliases = list(hub.item.record.get("aliases") or [])
        if canonical.entity_id(name) not in {canonical.entity_id(str(a)) for a in aliases}:
            ops.append(_edit(call, hub, aliases=[*aliases, name]))
    else:
        ops.append(call.op("verdict", {"id": entity, "type": "entity", "name": entity.replace("-", " ").title(),
                                       "aliases": [name],
                                       "sensitivity": proposal.get("sensitivity") or memory.labels().default}))
    claims = [r for r in rows.values() if r.item.record_type == "semantic" and not recall.held(r.item.record)
              and r.item.record.get("subject") in (alias, entity) and not r.item.record.get("merged_into")
              and not r.item.record.get("superseded_by")]

    def order(r: Any) -> tuple[str, str]:
        return str(r.item.record.get("valid_from") or ""), str(r.item.record.get("recorded_at") or "")

    merged: set[str] = set()
    by_value: dict[tuple[str, str], list[Any]] = {}
    for r in claims:
        by_value.setdefault((str(r.item.record.get("predicate")), canonical.value_key(r.item.record.get("value"))),
                            []).append(r)
    for same in by_value.values():
        if {r.item.record.get("subject") for r in same} != {alias, entity}:
            continue  # a duplicate within one name is a corroboration, already settled at write time
        keep, *newer = sorted(same, key=order)
        for r in newer:
            merged.add(r.item.record_id)
            ops.append(_edit(call, r, merged_into=keep.item.record_id))
    versions = []
    for r in claims:
        record = r.item.record
        start, recorded = records.as_date(record.get("valid_from")), records.as_datetime(record.get("recorded_at"))
        if r.item.record_id in merged or start is None or recorded is None:
            continue
        versions.append(supersession.ClaimVersion(r.item.record_id, entity, str(record.get("predicate")),
                                                  str(record.get("cardinality")), start, recorded))
    for rid, resolution in supersession.resolve(versions).items():
        if resolution.superseded_by is not None and resolution.valid_to is not None:
            ops.append(_edit(call, rows[rid], superseded_by=resolution.superseded_by,
                             valid_to=resolution.valid_to.isoformat()))
    return ops


def _settle_claims(memory: Memory, call: _Call, note_row: Any, verdict: str, rev: str) -> list[Op]:
    """The note's verdict settles the claims recorded from it. Approve ratifies each held claim whose words are
    still in the note (first-party trust; attribution stays as recorded) and supersedes what it replaces, as a live
    write would; a claim whose words the user removed is rejected. Reject rejects every claim citing the note,
    whoever wrote it, and reopens what those claims had closed."""
    note = note_row.item.record
    rows = {r.item.record_id: r for r in memory.index.rows(memory.store)}
    ops: list[Op] = []
    for claim_row in recall.citing(rows.values(), note_row.item.record_id):
        claim = claim_row.item.record
        if claim.get("ratification") == "rejected":
            continue
        if verdict == "reject" or not recall.quoted(claim, note):
            ops.append(_edit(call, claim_row, ratification="rejected"))
            ops += _reopen(call, rows, claim_row.item.record_id)
        elif claim.get("ratification") == "pending":
            ops.append(_edit(call, claim_row, ratification=None, trust="first-party", verdict_rev=rev))
            ops += _closes(call, rows, claim)
    return ops


def _reopen(call: _Call, rows: Mapping[str, Any], claim_id: str) -> list[Op]:
    """Undo the supersessions a rejected claim made: the claims it closed are open again."""
    return [_edit(call, r, superseded_by=None, valid_to=None) for r in rows.values()
            if r.item.record.get("superseded_by") == claim_id]


def _closes(call: _Call, rows: Mapping[str, Any], claim: Mapping[str, Any]) -> list[Op]:
    """A ratified cardinality-one claim closes the current claims with its key that started no later, as a live
    write would have."""
    if claim.get("cardinality") != "one":
        return []
    start = records.as_date(claim.get("valid_from"))
    out = []
    for r in rows.values():
        old = r.item.record
        if (r.item.record_id != claim["id"] and records.memory_type_of(old) is MemoryType.SEMANTIC
                and not recall.held(old) and not old.get("superseded_by") and old.get("subject") == claim.get("subject")
                and old.get("predicate") == claim.get("predicate")):
            old_from = records.as_date(old.get("valid_from"))
            if start is not None and old_from is not None and old_from <= start:
                out.append(_edit(call, r, superseded_by=claim["id"], valid_to=start.isoformat()))
    return out


def _conflict(memory: Memory, call: _Call, conflict_id: str, rev: str, verdict: str,
              change: str | None) -> dict[str, Any]:
    wal = wal_of(memory)
    found = next((c for c in wal.conflicts() if c.conflict_id == conflict_id), None)
    if found is None:
        return _refuse("not_pending", f"{conflict_id} is not an open conflict.", ("memory_review",),
                       "Call memory_review for the current items. Do not work around this limit.")
    if rev != recall.conflict_rev(found):
        return _refuse(Check.STALE_REVISION.value, f"{conflict_id} changed since it was shown (current revision "
                       f"{recall.conflict_rev(found)}).", ("memory_review",),
                       "Show the item to the user again and ask for a new verdict. Never reuse an earlier one.")
    if verdict not in ALLOWED["conflict"]:
        return _refuse("verdict_not_allowed", f"A conflict takes {', '.join(ALLOWED['conflict'])}, not {verdict}.",
                       ALLOWED["conflict"])
    if verdict == SKIP:
        return {"id": conflict_id, "kind": "conflict", "verdict": SKIP, "status": "pending"}
    held = wal.op(found.op_id)
    row = memory.index.get(found.store, found.record_id)
    if verdict == "reject" or held is None or row is None:
        wal.set_status([found.op_id], DROPPED, call.at, note=f"conflict {conflict_id}: the user kept their edit")
    else:
        value = found.ours if verdict == "approve" else change
        if verdict == "change" and not change:
            return _refuse(Check.SCHEMA_VALID.value, "A change verdict needs the value to write in `change`.",
                           ("memory_verdict with change",))
        # The user's value is the base: the store holds it, so the flusher applies this value over it.
        base = set_fields(row.item.record, {found.field: found.user})
        op = Op(new_id("wal", call.at), "verdict", found.store, found.record_id,
                set_fields(base, {found.field: value}), call.client, scope_name(call.client), call.refs, PENDING,
                call.at, (found.field,), row.item.revision, base)
        wal.set_status([found.op_id], DROPPED, call.at, note=f"conflict {conflict_id}: settled by {verdict}")
        wal.append([op], at=call.at)
    wal.settle(conflict_id, verdict, call.at)
    for other in wal.conflicts():
        if other.op_id == found.op_id:  # the held op's other fields are settled with it
            wal.settle(other.conflict_id, verdict, call.at)
    return {"id": conflict_id, "kind": "conflict", "verdict": verdict, "status": PENDING_COMMIT}


__all__ = ["verdict"]
