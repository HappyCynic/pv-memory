# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Configuration through proposals (add-onboarding): read the deployment's configuration, propose changes as lists of
operations, approve them through the review queue, and apply them as attributed changesets, live without a restart.

The configuration is the core store's three `_system/` configs (scopes, authorities, policies) as the index holds
them; its revision is a content hash of all three. A proposal is a list of operations:

- `{op: set, key, value}` sets the value at a key path such as `scopes/clients/chatgpt/read_labels`;
- `{op: add, key, value}` appends to a list (or, at a missing mapping key, sets it): `scopes/labels/kids`;
- `{op: remove, key, value}` removes a value from a list, or with no value removes a mapping key;
- `{op: relabel, from, to, records?}` moves claims from one label to another: the listed claims, or every claim carrying
  `from` (claims are superseded by relabelled copies, never edited).

Every check goes through the rules engine (`config_not_permitted`, `has_user_quote`, `config_invalid`,
`label_in_use`, `label_is_default`), when a proposal is filed and again, against the configuration as it is then,
when it is approved. A proposal never applies itself: only `memory_verdict` with the revision the user saw does.
"""
from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pv_memory.core import identity, records
from pv_memory.core import labels as label_list
from pv_memory.core.approvals import content_rev
from pv_memory.core.recall import PENDING_COMMIT, Memory, Refused
from pv_memory.core.rules import Check, CheckFn, Outcome, Refusal, Result, RulesEngine
from pv_memory.core.types import MemoryType
from pv_memory.storage.wal import Op

CONFIGS = ("scopes", "authorities", "policies")
OPS = ("set", "add", "remove", "relabel")
# Scope fields whose widening gives a client more access (own-scope changes are flagged).
ACCESS_FIELDS = ("read_labels", "may_write", "verdicts", "write_mode")


@dataclass(frozen=True)
class Configuration:
    configs: dict[str, dict[str, Any]]
    rev: str


def config_rev(configs: Mapping[str, Any]) -> str:
    return content_rev(json.dumps({n: configs.get(n) or {} for n in CONFIGS}, sort_keys=True, default=str))


def snapshot(memory: Memory) -> Configuration:
    """The configuration as one snapshot, with its revision."""
    configs = {name: copy.deepcopy(memory.config(name)) for name in CONFIGS}
    return Configuration(configs, config_rev(configs))


class OperationError(ValueError):
    def __init__(self, path: str, message: str):
        super().__init__(f"{path}: {message}")
        self.path = path


def _walk(configs: dict[str, Any], path: str, create: bool) -> tuple[Any, str]:
    """The container holding the path's last key, and that key."""
    parts = [p for p in str(path).split("/") if p]
    if len(parts) < 2 or parts[0] not in CONFIGS:
        raise OperationError(str(path), f"a path starts with one of {', '.join(CONFIGS)} and names a key")
    node: Any = configs
    for part in parts[:-1]:
        if not isinstance(node, dict):
            raise OperationError(path, f"{part!r} is not inside a mapping")
        if part not in node:
            if not create:
                raise OperationError(path, f"{part!r} does not exist")
            node[part] = {}
        node = node[part]
    if not isinstance(node, dict):
        raise OperationError(path, "the parent is not a mapping")
    return node, parts[-1]


def apply_operations(configs: Mapping[str, Any], operations: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """A copy of the configs with the operations applied (relabels change records, not configs)."""
    out: dict[str, Any] = copy.deepcopy(dict(configs))
    for i, op in enumerate(operations):
        kind = op.get("op")
        if kind not in OPS:
            raise OperationError(f"operation {i + 1}", f"op must be one of {', '.join(OPS)}")
        if kind == "relabel":
            if not op.get("from") or not op.get("to"):
                raise OperationError(f"operation {i + 1}", "relabel needs `from` and `to` labels")
            continue
        node, key = _walk(out, str(op.get("key") or ""), create=kind != "remove")
        value = op.get("value")
        if kind == "set":
            node[key] = copy.deepcopy(value)
        elif kind == "add":
            if isinstance(node.get(key), list):
                if value not in node[key]:
                    node[key].append(copy.deepcopy(value))
            elif key in node and not isinstance(node[key], list):
                raise OperationError(str(op["key"]), "already set; use set to change it")
            else:
                node[key] = copy.deepcopy(value)
        else:
            if key not in node:
                raise OperationError(str(op["key"]), "does not exist")
            if value is not None and isinstance(node[key], list):
                if value not in node[key]:
                    raise OperationError(str(op["key"]), f"{value!r} is not in the list")
                node[key].remove(value)
            else:
                del node[key]
    return out


def _labels_in_use(memory: Memory) -> dict[str, list[tuple[str, MemoryType | None]]]:
    """(record id, memory type) per label, over the core store's live records: a superseded claim no longer counts,
    since it is history kept under its old label."""
    labels = memory.labels()
    out: dict[str, list[tuple[str, MemoryType | None]]] = {}
    for row in memory.index.rows(memory.store):
        record = row.item.record
        kind = records.memory_type_of(record)
        if kind is None and row.item.record_type != "pin_request":
            continue
        if kind is MemoryType.SEMANTIC and record.get("superseded_by"):
            continue
        out.setdefault(labels.of(record), []).append((row.item.record_id, kind))
    return out


# Checks. Each reads a proposal context: may_configure, judges, user_quote, problems (path, message) of the
# configs after the operations, removed_labels with their record counts, default_label.

def _config_not_permitted(ctx: Mapping[str, Any]) -> Result:
    if not ctx.get("may_configure"):
        return Result(Check.CONFIG_NOT_PERMITTED, Outcome.BLOCK, "this client's scope may not record verdicts")
    return Result(Check.CONFIG_NOT_PERMITTED, Outcome.PASS)


def _has_quote(ctx: Mapping[str, Any]) -> Result:
    if not (ctx.get("user_quote") or "").strip():
        return Result(Check.HAS_USER_QUOTE, Outcome.BLOCK, "no verbatim quote from the user")
    return Result(Check.HAS_USER_QUOTE, Outcome.PASS)


def _config_invalid(ctx: Mapping[str, Any]) -> Result:
    if problems := ctx.get("problems"):
        path, message = problems[0]
        return Result(Check.CONFIG_INVALID, Outcome.BLOCK, f"{path}: {message}")
    return Result(Check.CONFIG_INVALID, Outcome.PASS)


def _label_is_default(ctx: Mapping[str, Any]) -> Result:
    if ctx.get("default_label") in (ctx.get("removed_labels") or {}):
        return Result(Check.LABEL_IS_DEFAULT, Outcome.BLOCK, f"{ctx['default_label']} is the default label")
    return Result(Check.LABEL_IS_DEFAULT, Outcome.PASS)


def _label_in_use(ctx: Mapping[str, Any]) -> Result:
    used = {label: n for label, n in (ctx.get("removed_labels") or {}).items() if n}
    if used:
        label, n = min(used.items())
        return Result(Check.LABEL_IN_USE, Outcome.BLOCK, f"{n} records carry {label}")
    return Result(Check.LABEL_IN_USE, Outcome.PASS)


CONFIG_CHECKS: Mapping[Check, CheckFn] = {
    Check.CONFIG_NOT_PERMITTED: _config_not_permitted,
    Check.HAS_USER_QUOTE: _has_quote,
    Check.CONFIG_INVALID: _config_invalid,
    Check.LABEL_IS_DEFAULT: _label_is_default,
    Check.LABEL_IN_USE: _label_in_use,
}
_ENGINE = RulesEngine(CONFIG_CHECKS)
_GATE = _ENGINE.gate("configure", ["config_not_permitted", "has_user_quote", "label_is_default", "label_in_use",
                                   "config_invalid"])


def judges(scopes: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(sorted(c for c, s in (scopes.get("clients") or {}).items() if s.get("verdicts")))


def may_configure(memory: Memory, client: str) -> bool:
    return bool(identity.scope_of(memory.config("scopes"), client).get("verdicts"))


def _refusal(result: Result, ctx: Mapping[str, Any]) -> Refusal:
    check = result.check
    if check is Check.CONFIG_NOT_PERMITTED:
        return Refusal(rule=check.value, message="Only clients that may record the user's verdicts may read or "
                       f"change the configuration; these may: {', '.join(ctx['judges']) or 'none'}.",
                       allowed=tuple(ctx["judges"]),
                       instruction="Ask the user to configure memory from one of those clients. Do not work around "
                                   "this limit.")
    if check is Check.HAS_USER_QUOTE:
        return Refusal(rule=check.value, message="A configuration change needs the user's own words asking for it "
                       "in user_quote.", allowed=("memory_configure with user_quote",))
    if check is Check.LABEL_IS_DEFAULT:
        return Refusal(rule=check.value, message=f"{result.reason}; choose another default first "
                       "(set scopes/default_label), then remove it.", allowed=("memory_configure",))
    if check is Check.LABEL_IN_USE:
        return Refusal(rule=check.value, message=f"{result.reason}, so the label cannot be removed yet. Relabel "
                       "them first with a relabel operation, then remove the label.",
                       allowed=("memory_configure with {op: relabel, from, to}",))
    return Refusal(rule=Check.CONFIG_INVALID.value, message=f"The change would leave the configuration invalid: "
                   f"{result.reason}.", allowed=("memory_configure with a valid change",))


@dataclass(frozen=True)
class Checked:
    """A proposal checked against one configuration snapshot."""

    after: dict[str, Any]
    relabels: dict[str, list[str]]  # target label -> record ids moved to it
    refusal: Refusal | None
    relabel_ids: tuple[list[str], ...] = ()  # each relabel operation's own record ids, in order, for the statement


def check(memory: Memory, client: str, operations: Sequence[Mapping[str, Any]], user_quote: str | None,
          current: Configuration) -> Checked:
    scopes = current.configs["scopes"]
    ctx: dict[str, Any] = {"may_configure": bool(identity.scope_of(scopes, client).get("verdicts")),
                           "judges": judges(scopes), "user_quote": user_quote}
    try:
        after = apply_operations(current.configs, operations)
        problems: list[tuple[str, str]] = []
        for name in CONFIGS:
            problems += [(f"{name}/{p}", m) for p, m in records.config_problems(name, after[name])]
    except OperationError as e:
        after, problems = current.configs, [(e.path, str(e).split(": ", 1)[-1])]
    defined = set(after["scopes"].get("clients") or {})
    for name, domain in sorted(((after.get("authorities") or {}).get("domains") or {}).items()):
        if missing := sorted(set(domain.get("clients") or ()) - defined):
            message = f"{', '.join(missing)} is not a configured client; the clients are {', '.join(sorted(defined))}"
            problems.append((f"authorities/domains/{name}/clients", message))
    unknown = [bad for op in operations if op.get("op") != "relabel"
               and (bad := records.config_key_problem(str(op.get("key") or "")))]
    problems = unknown + problems  # an unknown key is the first thing to fix
    before_labels, after_labels = label_list.from_scopes(scopes), label_list.from_scopes(after["scopes"])
    in_use = _labels_in_use(memory)
    relabels: dict[str, list[str]] = {}
    relabel_ids: list[list[str]] = []
    for op in operations:
        if op.get("op") == "relabel":
            source, target = str(op["from"]), str(op["to"])
            if not after_labels.defines(target):
                problems.append((f"relabel/{target}", f"{target!r} is not a label in `labels`"))
            carrying = in_use.get(source, [])
            if op.get("records"):  # only the listed records, each of which must carry `from`
                wanted = [str(r) for r in op["records"]]
                found = {rid for rid, _ in carrying}
                if missing := [r for r in wanted if r not in found]:
                    problems.append((f"relabel/{source}", (f"these records do not carry {source!r}: "
                                     f"{', '.join(missing[:10])}")))
                listed = [(rid, kind) for rid, kind in carrying if rid in set(wanted)]
                rest = [(rid, kind) for rid, kind in carrying if rid not in set(wanted)]
                carrying, in_use[source] = listed, rest
            else:
                in_use[source] = []
            others = [rid for rid, kind in carrying if kind is not MemoryType.SEMANTIC]
            if others:  # only claims can be superseded; other records are relabelled by the user
                problems.append((f"relabel/{source}", (f"only claims are relabelled through a proposal; edit the "
                                 f"label of these in your notes app: {', '.join(others[:10])}")))
            in_use[source] = in_use[source] + [(rid, kind) for rid, kind in carrying if kind is not MemoryType.SEMANTIC]
            moved = [rid for rid, kind in carrying if kind is MemoryType.SEMANTIC]
            relabels.setdefault(target, []).extend(moved)
            relabel_ids.append(moved)
    removed = before_labels.names - after_labels.names
    ctx.update(problems=problems, default_label=before_labels.default,
               removed_labels={label: len(in_use.get(label, [])) for label in removed})
    decision = _ENGINE.evaluate(_GATE, ctx)
    blocked = next((r for r in decision.results if r.outcome is Outcome.BLOCK), None)
    return Checked(after, relabels, _refusal(blocked, ctx) if blocked else None, tuple(relabel_ids))


def statement(operations: Sequence[Mapping[str, Any]], relabel_ids: Sequence[Sequence[str]]) -> str:
    """The change in plain words, for the review item. Each relabel lists only the records it moves itself."""
    parts = []
    moved = iter(relabel_ids)
    for op in operations:
        if op.get("op") == "relabel":
            ids = list(next(moved, []))
            listed = ", ".join(ids[:20]) + (f" and {len(ids) - 20} more" if len(ids) > 20 else "")
            parts.append(f"relabel {len(ids)} records from {op['from']} to {op['to']}" + (f": {listed}" if ids else ""))
        else:
            value = f" {json.dumps(op.get('value'), ensure_ascii=False)}" if op.get("value") is not None else ""
            parts.append(f"{op['op']} {op.get('key')}{value}")
    return "; ".join(parts)


def affects(client: str, operations: Sequence[Mapping[str, Any]], before: Mapping[str, Any],
            after: Mapping[str, Any]) -> list[str]:
    """The access fields a proposal widens for the client that proposed it."""
    old = (before.get("clients") or {}).get(client) or {}
    new = (after.get("clients") or {}).get(client) or {}
    widened = []
    for field_name in ("read_labels", "may_write"):
        gained = set(new.get(field_name) or ()) - set(old.get(field_name) or ())
        widened += [f"{field_name} + {g}" for g in sorted(gained)]
    if new.get("verdicts") and not old.get("verdicts"):
        widened.append("verdicts")
    order = ["none", "quarantine", "direct"]
    if new.get("write_mode") in order and old.get("write_mode") in order and \
            order.index(new["write_mode"]) > order.index(old["write_mode"]):
        widened.append(f"write_mode {old['write_mode']} -> {new['write_mode']}")
    return widened


def describe(memory: Memory, client: str) -> dict[str, Any]:
    """memory_config: the configuration a user may set, with its revision. Clients that may not record verdicts are
    refused."""
    current = snapshot(memory)
    scopes = current.configs["scopes"]
    if not identity.scope_of(scopes, client).get("verdicts"):
        ctx = {"judges": judges(scopes)}
        raise Refused(_refusal(Result(Check.CONFIG_NOT_PERMITTED, Outcome.BLOCK), ctx))
    labels = label_list.from_scopes(scopes)
    return {"rev": current.rev,
            "labels": [{"name": n, "description": d} for n, d in labels.descriptions.items()],
            "default_label": labels.default, "clients": scopes.get("clients") or {},
            "authorities": current.configs["authorities"].get("domains") or {},
            "recall": current.configs["policies"].get("recall") or {},
            "committer": current.configs["policies"].get("committer") or {},
            "onboarding_guide": _guide(memory, client)}


def _guide(memory: Memory, client: str) -> str:
    """The onboarding questions, the same text as the `onboarding` prompt, so an agent that cannot fetch MCP prompts
    can run onboarding at any time."""
    from pv_memory.core import onboarding

    return onboarding.prompt(memory, client)


def _ops(change: Any) -> list[dict[str, Any]]:
    if isinstance(change, str):
        try:
            change = json.loads(change)
        except ValueError as e:
            raise OperationError("change", "must be a list of operations (JSON)") from e
    if isinstance(change, Mapping):
        change = [change]
    if not isinstance(change, list) or not change or not all(isinstance(o, Mapping) for o in change):
        raise OperationError("change", "must be a non-empty list of operations")
    return [dict(o) for o in change]


def propose(memory: Memory, *, client: str, handle: str, change: Any, user_quote: str | None,
            now: datetime | None = None) -> dict[str, Any]:
    """memory_configure: validate a change and file it as a pending config_change review item. Nothing is applied."""
    from pv_memory.core.writes import new_id, wal_of

    now = now or datetime.now(UTC)
    current = snapshot(memory)
    try:
        operations = _ops(change)
    except OperationError as e:
        return Refusal(rule=Check.CONFIG_INVALID.value, message=f"The change is not valid: {e}.",
                       allowed=("memory_configure with a list of operations",)).to_dict()
    checked = check(memory, client, operations, user_quote, current)
    if checked.refusal is not None:
        return checked.refusal.to_dict()
    widened = affects(client, operations, current.configs["scopes"], checked.after["scopes"])
    text = statement(operations, checked.relabel_ids)
    if widened:
        text = f"{client} asks for more access for itself ({', '.join(widened)}): {text}"
    proposal = {"id": new_id("cfg", now.timestamp()), "client": client, "handle": handle, "operations": operations,
                "user_quote": user_quote, "statement": text, "affects_proposer": bool(widened),
                "base_rev": current.rev, "relabels": checked.relabels}
    wal_of(memory).add_proposal(proposal, now.timestamp())
    item = review_item(memory, proposal, current)
    return {"id": proposal["id"], "rev": item["rev"], "status": "pending_review", "statement": text,
            "affects_proposer": bool(widened),
            "message": "Filed for the user's review. Nothing changes until the user approves it in memory_review."}


_ABSENT = "<absent>"


def _target(configs: Mapping[str, Any], op: Mapping[str, Any]) -> Any:
    """What an operation's target holds now: the value at its key, or for a relabel the labels involved."""
    if op.get("op") == "relabel":
        return ["relabel", op.get("from"), op.get("to"), op.get("records"),
                sorted(label_list.from_scopes(configs["scopes"]).names)]
    node: Any = configs
    for part in [p for p in str(op.get("key") or "").split("/") if p]:
        if not isinstance(node, Mapping) or part not in node:
            return _ABSENT
        node = node[part]
    return node


def item_rev(proposal: Mapping[str, Any], current: Configuration) -> str:
    """A proposal's revision: its operations and what their targets hold now, so a change to anything the proposal
    touches between showing and approving makes the verdict stale, while approving another proposal that touches
    other keys does not. Approval re-validates the whole configuration either way."""
    targets = [_target(current.configs, op) for op in proposal["operations"]]
    return content_rev(json.dumps([proposal["operations"], targets], sort_keys=True, default=str))


def review_item(memory: Memory, proposal: Mapping[str, Any], current: Configuration | None = None) -> dict[str, Any]:
    current = current or snapshot(memory)
    return {"id": proposal["id"], "kind": "config_change", "statement": proposal["statement"],
            "rev": item_rev(proposal, current), "user_quote": proposal.get("user_quote"),
            "client": proposal.get("client"), "affects_proposer": bool(proposal.get("affects_proposer"))}


def decide(memory: Memory, *, client: str, proposal_id: str, rev: str, verdict: str, change: Any,
           handle: str | None, now: datetime | None = None) -> dict[str, Any]:
    """memory_verdict on a config_change item. Approve (or change: approve a revised list of operations) re-checks
    the change against the configuration as it is now and applies it; reject closes the item; skip leaves it."""
    from pv_memory.core.writes import _Call, new_id, overlay, scope_name, wal_of

    now = now or datetime.now(UTC)
    wal = wal_of(memory)
    proposal = wal.proposal(proposal_id)
    if proposal is None or proposal["status"] != "pending":
        return Refusal(rule="not_pending", message=f"{proposal_id} is not a pending configuration proposal.",
                       allowed=("memory_review",)).to_dict()
    current = snapshot(memory)
    shown = item_rev(proposal, current)
    if rev != shown:
        return Refusal(rule=Check.STALE_REVISION.value, message=f"{proposal_id} or the configuration it changes "
                       f"changed since it was shown (current revision {shown}).", allowed=("memory_review",),
                       instruction="Show the item to the user again and ask for a new verdict. Never reuse an "
                                   "earlier one.").to_dict()
    if verdict == "skip":
        return {"id": proposal_id, "kind": "config_change", "verdict": "skip", "status": "pending"}
    if verdict == "reject":
        wal.close_proposal(proposal_id, "rejected", now.timestamp())
        return {"id": proposal_id, "kind": "config_change", "verdict": "reject", "status": "closed"}
    operations = proposal["operations"]
    if verdict == "change":
        try:
            operations = _ops(change)
        except OperationError as e:
            return Refusal(rule=Check.CONFIG_INVALID.value, message=f"The changed version is not valid: {e}.",
                           allowed=("memory_verdict with change holding a list of operations",)).to_dict()
    checked = check(memory, client, operations, proposal.get("user_quote"), current)
    if checked.refusal is not None:
        return checked.refusal.to_dict()
    checked.after["scopes"].pop("onboarding_template_rev", None)  # the first approved change ends onboarding
    call = _Call(memory, client, tuple(r for r in (handle, proposal_id) if r), now)
    ops: list[Op] = []
    for name in CONFIGS:
        if checked.after[name] != current.configs[name]:
            record = {"config": name, "data": checked.after[name], "proposal": proposal_id,
                      "proposed_by": proposal["client"], "approved_by": client,
                      "user_quote": proposal.get("user_quote")}
            ops.append(Op(new_id("wal", call.at), "config", memory.store, f"config:{name}", record, client,
                          scope_name(client), call.refs, created_at=call.at, base_record=current.configs[name]))
    ops += _relabel_ops(memory, call, checked.relabels, now)
    wal.append(ops, at=now.timestamp())
    overlay(memory.index, ops)
    wal.close_proposal(proposal_id, "applied", now.timestamp())
    return {"id": proposal_id, "kind": "config_change", "verdict": verdict, "status": PENDING_COMMIT,
            "applied": [op.record_id for op in ops]}


def _relabel_ops(memory: Memory, call: Any, relabels: Mapping[str, Sequence[str]], now: datetime) -> list[Any]:
    """Supersede each relabelled claim with a copy carrying the new label (records are never rewritten in place)."""
    from pv_memory.core.conflicts import set_fields
    from pv_memory.core.writes import new_id

    ops = []
    for target, ids in relabels.items():
        for record_id in ids:
            row = memory.index.get(memory.store, record_id)
            if row is None:
                continue
            old = row.item.record
            kind = records.memory_type_of(old)
            prefix = str(old.get("id", "rec-x")).split("-", 1)[0]
            new = {k: v for k, v in old.items() if k not in ("body", "superseded_by", "valid_to")}
            new.update(id=new_id(prefix, call.at), sensitivity=target)
            if kind is MemoryType.SEMANTIC:
                new["recorded_at"] = now.isoformat()
            if old.get("body"):
                new["body"] = old["body"]
            ops.append(call.op("relabel", new))
            if kind is MemoryType.SEMANTIC:
                closed = set_fields(old, {"superseded_by": new["id"], "valid_to": now.date().isoformat()})
                ops.append(call.op("supersede", closed, fields=("superseded_by", "valid_to"), base=row))
    return ops
