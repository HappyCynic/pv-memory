# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The flusher: one attributed changeset per store, the ledger and activity record, conflicts and lost writes."""
import re
import shutil
import subprocess
from datetime import UTC, datetime, timedelta

import pytest
from conftest import claim_text, memory_for

from pv_memory.core import flush, recall, writes
from pv_memory.storage.backends import open_store
from pv_memory.storage.backends.obsidian import ObsidianStore
from pv_memory.storage.system import SystemStore
from pv_memory.storage.wal import Op, Wal

NOW = datetime(2026, 11, 20, 15, tzinfo=UTC)
LATER = NOW + timedelta(minutes=6)


class Deployment:
    """A files-mode core and episodes store, with the log, index, journal and a system store, in core's hands."""

    def __init__(self, tmp_path, vault, monkeypatch):
        monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
        monkeypatch.setenv("PV_MEMORY_ON_BEHALF_OF", "Jane Doe")
        self.vault = vault
        self.episodes = tmp_path / "mem-episodes"
        shutil.copytree("vault-templates/mem-episodes", self.episodes)
        self.memory = memory_for(vault, self.episodes)
        self.memory.wal = Wal()
        self.memory.episodes_store = "mem-episodes"
        self.stores = {vault.name: open_store(None, vault), "mem-episodes": open_store(None, self.episodes)}
        self.system = SystemStore(tmp_path / "mem-system")

    def remember(self, *claims, client="claude", ref="r1", handle="ctx-claude", at=NOW):
        return writes.remember(self.memory, client=client, client_ref=ref, claims=list(claims), handle=handle, now=at)

    def flush(self, at=LATER):
        return flush.flush(wal=self.memory.wal, stores=self.stores, index=self.memory.index,
                           journal=self.memory.journal, system=self.system, core_store=self.vault.name, now=at)

    def system_git(self, *args):
        return subprocess.run(["git", "-C", str(self.system.root), *args], check=True, capture_output=True,
                              text=True).stdout


@pytest.fixture
def dep(tmp_path, vault, monkeypatch):
    return Deployment(tmp_path, vault, monkeypatch)


def claim(value="Acme Corp", **fields):
    base = {"statement": f"Jane works at {value}", "subject": "Jane Doe", "predicate": "works_at", "value": value,
            "source_kind": "user_stated", "user_quote": f"Jane is at {value}", "sensitivity": "personal"}
    return {k: v for k, v in {**base, **fields}.items() if v is not None}


def ids(receipt):
    return [i["id"] for i in receipt["items"]]


# Flushing

def test_write_path__flushing__batch_on_count(dep):
    for i in range(20):
        dep.remember(claim(f"hobby {i}", predicate="likes", statement=f"Jane likes hobby {i}"), ref=f"r{i}",
                     at=NOW + timedelta(seconds=i))
    assert flush.due(dep.memory.wal, dep.memory.config("policies"), (NOW + timedelta(minutes=1)).timestamp())
    done = dep.flush(at=NOW + timedelta(minutes=1))
    assert len(done.committed()) == 20 and dep.memory.wal.ops() == []
    claims = list(dep.stores[dep.vault.name].records("semantic"))
    assert len(claims) == 20
    got = recall.get(dep.memory, claims[0]["id"], client="claude", now=LATER)
    assert got["found"] and "status" not in got["item"]


def test_write_path__flushing__interval_from_policies(dep):
    policies = dep.memory.config("policies")
    policies["committer"] = {"interval_minutes": 15, "max_ops": 20}
    dep.memory.index.put_config(dep.memory.store, "policies", policies)
    dep.remember(claim())
    assert not flush.due(dep.memory.wal, dep.memory.config("policies"), (NOW + timedelta(minutes=5)).timestamp())
    assert flush.run_if_due(dep.memory, dep.stores, dep.system, now=NOW + timedelta(minutes=5)) is None
    assert flush.due(dep.memory.wal, dep.memory.config("policies"), (NOW + timedelta(minutes=15)).timestamp())
    assert flush.run_if_due(dep.memory, dep.stores, dep.system, now=NOW + timedelta(minutes=15)).committed()


def test_write_path__flushing__refused_changeset_retried(dep, monkeypatch):
    (dep.vault / "10-semantic" / "claims" / "jane-doe--lives_in--00SPRG.md").write_text(claim_text(
        "Jane lives in Springfield.\n", id="clm-01JB0000SPRG", predicate="lives_in", value="Springfield",
        statement="Jane lives in Springfield", valid_from="2025-01-01"), encoding="utf-8")
    dep.memory = memory_for(dep.vault, dep.episodes)
    dep.memory.wal = Wal()
    dep.remember(claim("Shelbyville", predicate="lives_in", statement="Jane lives in Shelbyville",
                       valid_from="2026-10-01"))
    store = dep.stores[dep.vault.name]
    path = dep.vault / "10-semantic" / "claims" / "jane-doe--lives_in--00SPRG.md"
    apply = store.apply

    def user_edits_body_meanwhile(changeset):
        """The user edits the claim's body between the flusher's read and its write."""
        path.write_text(path.read_text(encoding="utf-8") + "She loved it there.\n", encoding="utf-8")
        store.apply = apply  # only once
        return apply(changeset)

    store.apply = user_edits_body_meanwhile
    first = dep.flush()
    assert first.stores[0].stale == ["clm-01JB0000SPRG"]
    (pending,) = dep.memory.wal.ops()
    assert pending.record_id == "clm-01JB0000SPRG" and pending.status == "pending"
    second = dep.flush(at=LATER + timedelta(minutes=1))
    assert second.committed() == [pending.op_id] and dep.memory.wal.ops() == []
    record, _ = store.get("clm-01JB0000SPRG")
    assert record["superseded_by"] and record["body"].endswith("She loved it there.\n")


# Attribution

def test_write_path__attribution__trailers_on_the_ledger(dep):
    dep.remember(claim(), client="claude", handle="ctx-claude")
    writes.log_episode(dep.memory, client="chatgpt", handle="ctx-chatgpt", summary="Talked about Jane's new job",
                       quotes=["Jane just started at Acme"], now=NOW)
    done = dep.flush()
    assert {s.store for s in done.stores if s.committed} == {dep.vault.name, "mem-episodes"}
    log = dep.system_git("log", "--format=%B%x00").split("\x00")
    messages = [m for m in log if "Op-Ids:" in m]
    assert len(messages) == 2  # one ledger commit per store
    every = "\n".join(messages)
    for key in ("Op-Ids", "Refs", "On-Behalf-Of: Jane Doe", "Client", "Scope"):
        assert key in every
    assert "ctx-claude" in every and "ctx-chatgpt" in every and "claude" in every and "chatgpt" in every
    rows = dep.system.rows(f"ledger/{LATER.strftime('%Y-%m')}.jsonl")
    assert {r["store"] for r in rows} == {dep.vault.name, "mem-episodes"}
    assert all(rec["hash"] for r in rows for rec in r["records"])
    (log_file,) = dep.episodes.rglob("2026-11-20--chatgpt.md")
    assert "Talked about Jane's new job" in log_file.read_text(encoding="utf-8")


def test_write_path__attribution__missing_refs_refused(dep):
    record = {"id": "clm-01JB00000NOREF", "type": "semantic", "statement": "x"}
    dep.memory.wal.append([Op("wal-01JB0000000000000000000NOREF", "remember", dep.vault.name, record["id"], record,
                              "claude", "sc-claude", (), created_at=NOW.timestamp())])
    done = dep.flush()
    assert done.stores[0].refused == "refs_missing" and not done.committed()
    assert [op.status for op in dep.memory.wal.ops()] == ["pending"]
    assert not (dep.system.root / ".git").exists() or "NOREF" not in dep.system_git("log", "--format=%B")


def test_write_path__attribution__activity_record_appended(dep):
    receipt = dep.remember(claim(), claim("tea", predicate="likes", statement="Jane likes tea"),
                           claim("sailing", predicate="likes", statement="Jane likes sailing"))
    dep.flush()
    text = (dep.vault / "_system" / "activity" / "2026-11-20.md").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line.startswith("- ")]
    assert len(lines) == 3 and all("claude" in line for line in lines)
    for record_id in ids(receipt):
        assert record_id in text


def test_write_path__attribution__system_store_created_when_missing(dep, tmp_path):
    remote = tmp_path / "mem-system-backup.git"
    subprocess.run(["git", "init", "--quiet", "--bare", "-b", "main", str(remote)], check=True)
    dep.system = SystemStore(tmp_path / "fresh" / "mem-system", remote=str(remote))
    assert not dep.system.root.exists()
    dep.remember(claim())
    dep.flush()
    assert (dep.system.root / ".git").is_dir() and dep.system.rows(f"ledger/{LATER.strftime('%Y-%m')}.jsonl")
    pushed = subprocess.run(["git", "--git-dir", str(remote), "log", "--format=%B", "main"], check=True,
                            capture_output=True, text=True).stdout
    assert "Op-Ids:" in pushed


def test_write_path__attribution__access_journal_drained(dep):
    item = dep.remember(claim())["items"][0]
    recall.get(dep.memory, item["id"], client="claude", now=NOW)
    dep.flush()
    rows = dep.system.rows("journal/2026-11-20.jsonl")
    assert any(r["record_id"] == item["id"] and r["kind"] == "retrieved" for r in rows)
    dep.flush(at=LATER + timedelta(minutes=1))
    assert len(dep.system.rows("journal/2026-11-20.jsonl")) == len(rows)  # drained once


# Conflicts

def _supersede_springfield(dep):
    path = dep.vault / "10-semantic" / "claims" / "jane-doe--lives_in--00SPRG.md"
    path.write_text(claim_text("Jane lives in Springfield.\n", id="clm-01JB0000SPRG", predicate="lives_in",
                               value="Springfield", statement="Jane lives in Springfield", valid_from="2025-01-01"),
                    encoding="utf-8")
    dep.memory = memory_for(dep.vault, dep.episodes)
    dep.memory.wal = Wal()
    dep.remember(claim("Shelbyville", predicate="lives_in", statement="Jane lives in Shelbyville",
                       valid_from="2026-10-01"))
    return path


def test_conflicts__field_by_field_comparison__different_fields_merge(dep):
    path = _supersede_springfield(dep)
    path.write_text(path.read_text(encoding="utf-8").replace("Jane lives in Springfield.\n",
                                                             "Jane lives in Springfield.\nMy notes about her street.\n"),
                    encoding="utf-8")
    done = dep.flush()
    assert len(done.committed()) == 2 and not dep.memory.wal.conflicts()
    record, _ = dep.stores[dep.vault.name].get("clm-01JB0000SPRG")
    assert record["superseded_by"] and "My notes about her street." in record["body"]


def _pin_request_conflict(dep, user_statement):
    item = dep.remember(claim(statement="Never book me on red-eye flights", pin_request=True,
                              user_quote="Pin this: never red-eyes"))["items"][0]
    dep.flush()
    store = dep.stores[dep.vault.name]
    base, rev = store.get(item["id"])
    ours = {**base, "statement": "Never book me on overnight flights"}
    dep.memory.wal.append([Op("wal-01JB000000000000000000CHNG", "verdict", dep.vault.name, item["id"], ours,
                              "claude", "sc-claude", ("ctx-claude",), created_at=LATER.timestamp(),
                              fields=("statement",), base_rev=rev, base_record=base)])
    path = dep.vault / "00-pinned" / "_requests" / f"{item['id']}.md"
    path.write_text(path.read_text(encoding="utf-8").replace("Never book me on red-eye flights", user_statement),
                    encoding="utf-8")
    return item, path


def test_conflicts__field_by_field_comparison__same_field_held(dep):
    item, path = _pin_request_conflict(dep, "Never book me on flights after 9pm")
    before = path.read_bytes()
    done = dep.flush(at=LATER + timedelta(minutes=10))
    assert done.stores[0].held == ["wal-01JB000000000000000000CHNG"] and path.read_bytes() == before
    (conflict,) = dep.memory.wal.conflicts()
    assert (conflict.record_id, conflict.field, conflict.user, conflict.ours) == (
        item["id"], "statement", "Never book me on flights after 9pm", "Never book me on overnight flights")
    listed = recall.review(dep.memory, client="claude", limit=10)["items"]
    assert listed[0]["kind"] == "conflict" and listed[0]["record"] == item["id"]


def test_conflicts__field_by_field_comparison__same_value_is_no_conflict(dep):
    _pin_request_conflict(dep, "Never book me on overnight flights")
    done = dep.flush(at=LATER + timedelta(minutes=10))
    assert done.committed() == ["wal-01JB000000000000000000CHNG"] and not dep.memory.wal.conflicts()


def test_conflicts__conflict_review__never_auto_resolved(dep):
    item, path = _pin_request_conflict(dep, "Never book me on flights after 9pm")
    dep.flush(at=LATER + timedelta(minutes=10))
    before = path.read_bytes()
    for i in range(10):
        dep.flush(at=LATER + timedelta(minutes=20 + i * 10))
    assert path.read_bytes() == before
    assert [op.status for op in dep.memory.wal.ops() if op.record_id == item["id"]] == ["held"]
    assert len(dep.memory.wal.conflicts()) == 1
    assert recall.review(dep.memory, client="claude")["items"][0]["kind"] == "conflict"


def test_conflicts__lost_writes_caught__overwritten_by_sync(dep, monkeypatch):
    item = dep.remember(claim())["items"][0]
    original = ObsidianStore._write

    def sync_overwrites(self, path, text):
        data = original(self, path, text)
        if "claims" in path:
            (self.vault.root / path).write_text(re.sub("Acme Corp", "Initech", text), encoding="utf-8")
        return data

    monkeypatch.setattr(ObsidianStore, "_write", sync_overwrites)
    done = dep.flush()
    assert not done.committed() and done.stores[0].held
    assert [op.status for op in dep.memory.wal.ops() if op.record_id == item["id"]] == ["held"]
    assert any(c.record_id == item["id"] for c in dep.memory.wal.conflicts())


# Write tools

def test_write_path__write_tools__explicit_supersede(dep):
    first = dep.remember(claim("Initech", user_quote="Jane works at Initech"))["items"][0]
    dep.flush()
    result = writes.supersede(dep.memory, client="claude", old_id=first["id"], value="Acme Corp",
                              user_quote="Actually Jane moved to Acme", handle="ctx-claude", now=LATER)
    assert result["old_id"] == first["id"] and first["id"] in result["superseded"]
    current = recall.recall(dep.memory, "Where does Jane work?", client="claude", now=LATER).to_dict()
    assert [i["statement"] for i in current["items"]] == ["Jane works at Acme Corp"]
    dep.flush(at=LATER + timedelta(minutes=6))
    old, _ = dep.stores[dep.vault.name].get(first["id"])
    assert (old["value"], old["superseded_by"]) == ("Initech", result["id"])
    history = recall.get(dep.memory, first["id"], client="claude", include=["history"], now=LATER)
    assert [h["statement"] for h in history["history"]] == ["Jane works at Initech", "Jane works at Acme Corp"]


def test_write_path__write_tools__episode_appended(dep):
    writes.log_episode(dep.memory, client="claude", handle="ctx-claude", summary="Planned the Lisbon trip",
                       topic="travel", quotes=["Book the window seat"], decisions=["Fly on the 12th"], now=NOW)
    dep.flush()
    (path,) = dep.episodes.rglob("2026-11-20--claude.md")
    first = path.read_text(encoding="utf-8")
    assert "## 15:00 · travel" in first and "Planned the Lisbon trip ^ep-" in first and "“Book the window seat”" in first
    writes.log_episode(dep.memory, client="claude", handle="ctx-claude", summary="Chose a hotel", now=LATER)
    dep.flush(at=LATER + timedelta(minutes=6))
    second = path.read_text(encoding="utf-8")
    assert second.startswith(first) and "Chose a hotel" in second[len(first):]
    (log,) = dep.stores["mem-episodes"].records("episode-log")
    assert [s["summary"] for s in log["sections"]] == ["Planned the Lisbon trip", "Chose a hotel"]


def test_write_path__write_tools__attachment_ids_only(dep):
    refused = dep.remember(claim(attachments=["att-01JB0000GONE"]))["items"][0]
    assert refused["rule"] == "attachments_exist" and "att-01JB0000GONE" in refused["message"]
    (dep.vault / "40-attachments" / "att-01JB0000RCPT.md").write_text(
        "---\nid: att-01JB0000RCPT\ntype: attachment\ndigest: " + "a" * 64 + "\nmime_type: application/pdf\n"
        "size: 10\nsource_kind: user_upload\ntrust: first-party\nsensitivity: personal\n---\n", encoding="utf-8")
    dep.memory = memory_for(dep.vault, dep.episodes)
    dep.memory.wal = Wal()
    stored = dep.remember(claim(attachments=["att-01JB0000RCPT"]), ref="r2")["items"][0]
    assert stored["route"] == "semantic"
    assert dep.memory.index.get(dep.memory.store, stored["id"]).item.record["attachments"] == ["att-01JB0000RCPT"]


def test_write_path__write_tools__feedback_recorded(dep):
    item = dep.remember(claim())["items"][0]
    dep.flush()
    row = dep.memory.index.get(dep.memory.store, item["id"])
    before = recall._activation(dep.memory, row, recall.MemoryType.SEMANTIC, 1.0, dep.memory.settings(), LATER)
    writes.feedback(dep.memory, client="claude", ids=[item["id"]], signal="used", now=LATER)
    after = recall._activation(dep.memory, row, recall.MemoryType.SEMANTIC, 1.0, dep.memory.settings(), LATER)
    assert after > before
    assert not [i for i in recall.review(dep.memory, client="claude", limit=10)["items"] if i["kind"] == "feedback"]
    out = writes.feedback(dep.memory, client="chatgpt", ids=[item["id"]], signal="wrong", note="She left Acme",
                          now=LATER + timedelta(minutes=1))
    assert out["recorded"] == [item["id"]] and "review" in out["message"]
    (flagged,) = [i for i in recall.review(dep.memory, client="claude", limit=10)["items"] if i["kind"] == "feedback"]
    assert (flagged["id"], flagged["signal"], flagged["client"], flagged["notes"]) == (
        item["id"], "wrong", "chatgpt", ["She left Acme"])
    assert dep.memory.wal.ops() == []  # feedback never reaches a store


def test_write_path__write_tools__checkpoint_handed_off(dep):
    saved = writes.checkpoint(dep.memory, client="claude-code", handle="ctx-cc", action="save", task="lisbon-trip",
                              state="Flights booked; hotel still open", now=NOW)
    assert saved["saved"]
    ctx = recall.context(dep.memory, client="claude", now=NOW + timedelta(hours=71)).to_dict()
    assert [(h["task"], h["client"]) for h in ctx["handoffs"]] == [("lisbon-trip", "claude-code")]
    read = writes.checkpoint(dep.memory, client="claude", handle="ctx-claude", action="read", task="lisbon-trip",
                             now=NOW + timedelta(hours=71))
    assert read["handoffs"][0]["state"] == "Flights booked; hotel still open"
    gone = NOW + timedelta(hours=73)
    assert recall.context(dep.memory, client="claude", now=gone).to_dict()["handoffs"] == []
    assert writes.checkpoint(dep.memory, client="claude", handle="ctx-claude", action="read", now=gone)["handoffs"] == []
    dep.flush(at=gone)
    assert dep.memory.journal.checkpoints(0) == []  # the flusher deleted it
    assert not list(dep.vault.rglob("*lisbon*")) and dep.memory.wal.ops() == []  # never written to a store


# Verdicts

def _review(dep, client="claude", **kw):
    return recall.review(dep.memory, client=client, limit=20, **kw)["items"]


def _verdict(dep, item, verdict, client="claude", **kw):
    from pv_memory.core import verdicts

    return verdicts.verdict(dep.memory, client=client, item_id=item["id"], rev=item["rev"], verdict=verdict,
                            handle=f"ctx-{client}", now=LATER, **kw)


def test_write_path__verdicts__pin_approved_for_the_content_shown(dep):
    dep.remember(claim(statement="Never book me on red-eye flights", pin_request=True,
                       user_quote="Pin this: never red-eyes", sensitivity="general"))
    (request,) = [i for i in _review(dep) if i["kind"] == "pin_request"]
    out = _verdict(dep, request, "approve")
    (pin_id,) = out["created"]
    dep.flush(at=LATER + timedelta(minutes=6))
    pin, _ = dep.stores[dep.vault.name].get(pin_id)
    assert (pin["statement"], pin["user_quote"], pin["approved_by"]) == (
        "Never book me on red-eye flights", "Pin this: never red-eyes", "user")
    from pv_memory.core.approvals import approvable_text, content_rev
    assert pin["approved_rev"] == content_rev(approvable_text(pin))
    ctx = recall.context(dep.memory, client="claude", now=LATER).to_dict()
    pinned = [p for p in ctx["pinned"] if p["id"] == pin_id]
    assert pinned and "approval" not in pinned[0]
    assert not [i for i in _review(dep) if i["kind"] == "pin_request"]


def test_write_path__verdicts__quarantine_item_approved(dep):
    dep.remember(claim("Fabrikam", statement="Jane works at Fabrikam", source_kind="email", user_quote=None))
    (item,) = [i for i in _review(dep) if i["kind"] == "quarantine"]
    out = _verdict(dep, item, "approve")
    (claim_id,) = out["created"]
    record = dep.memory.index.get(dep.memory.store, claim_id).item.record
    assert (record["trust"], record["verdict_rev"], record["subject"], record["predicate"]) == (
        "first-party", item["rev"], "jane-doe", "works_at")
    found = recall.recall(dep.memory, "Where does Jane work?", client="claude", now=LATER).to_dict()
    assert [i["statement"] for i in found["items"]] == ["Jane works at Fabrikam"]


def test_write_path__verdicts__lapsed_skill_reapproved(dep):
    from pv_memory.core.approvals import approvable_text, content_rev
    from pv_memory.storage.backends.obsidian.codec import decode

    skill = dep.vault / "20-procedural" / "boat-checklist" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    text = ("---\nname: boat-checklist\ndescription: How to prepare the sailboat before a trip.\nmetadata:\n"
            "  pv_type: procedural\n  status: approved\n  approved_rev: {rev}\n---\n1. Check the bilge pump.\n")
    rev = content_rev(approvable_text(decode(text.format(rev="0" * 16))))
    skill.write_text(text.format(rev=rev).replace("bilge pump.", "bilge pump and the sails."), encoding="utf-8")
    dep.memory = memory_for(dep.vault, dep.episodes)
    dep.memory.wal = Wal()
    query = "How to prepare the sailboat? bilge pump"
    assert recall.recall(dep.memory, query, client="claude", now=LATER).to_dict().get("items", []) == []
    current = content_rev(approvable_text(dep.memory.index.get(dep.memory.store, "boat-checklist").item.record))
    out = _verdict(dep, {"id": "boat-checklist", "rev": current}, "approve")
    assert out["verdict"] == "approve"
    returned = recall.recall(dep.memory, query, client="claude", now=LATER).to_dict()["items"]
    assert [i["id"] for i in returned] == ["boat-checklist"]
    dep.flush(at=LATER + timedelta(minutes=6))
    assert "approved_rev: " + current in skill.read_text(encoding="utf-8")


def test_write_path__verdicts__stale_revision_refused(dep):
    dep.remember(claim(statement="Never book me on red-eye flights", pin_request=True, user_quote="Pin this"))
    (request,) = [i for i in _review(dep) if i["kind"] == "pin_request"]
    dep.flush()
    path = next((dep.vault / "00-pinned" / "_requests").glob("*.md"))
    path.write_text(path.read_text(encoding="utf-8").replace("red-eye", "overnight"), encoding="utf-8")
    from pv_memory.core import indexing
    indexing.update(dep.memory.index, dep.memory.store, dep.stores[dep.vault.name])
    out = _verdict(dep, request, "approve")
    assert out["rule"] == "stale_revision" and "show the item to the user again" in out["instruction"].lower()
    current = next(i for i in _review(dep) if i["kind"] == "pin_request")["rev"]
    assert current in out["message"] and dep.memory.wal.ops() == []


def test_write_path__verdicts__verdict_outside_scope_refused(dep):
    dep.remember(claim(statement="Never book me on red-eye flights", pin_request=True, user_quote="Pin this",
                       sensitivity="general"))
    (request,) = [i for i in _review(dep, client="gemini") if i["kind"] == "pin_request"]
    assert request["verdicts"] == []
    out = _verdict(dep, {**request, "rev": request["rev"]}, "approve", client="gemini")
    assert out["rule"] == "scope_allows" and "claude" in out["allowed"] and "gemini" not in out["allowed"]


def test_recall__review_queue__write_path_items_listed(dep):
    _pin_request_conflict(dep, "Never book me on flights after 9pm")
    dep.flush(at=LATER + timedelta(minutes=10))
    dep.remember(claim("tea", predicate="likes", statement="Jane likes tea", source_kind="client_inferred",
                       user_quote=None, override_reason="She ordered tea three times"), ref="r2")
    dep.remember(claim(statement="Always fly direct", pin_request=True, user_quote="Pin: always direct"), ref="r3")
    kinds = [i["kind"] for i in _review(dep)]
    assert kinds[:4] == ["conflict", "override", "pin_request", "pin_request"]
    listed = _review(dep)
    assert "ratify" in listed[1]["verdicts"] and all(len(i["rev"]) == 16 for i in listed)


def test_conflicts__conflict_review__conflict_settled_by_the_user(dep):
    item, _ = _pin_request_conflict(dep, "Never book me on flights after 9pm")
    dep.flush(at=LATER + timedelta(minutes=10))
    (conflict,) = [i for i in _review(dep) if i["kind"] == "conflict"]
    out = _verdict(dep, conflict, "reject")
    assert out["verdict"] == "reject"
    dep.flush(at=LATER + timedelta(minutes=20))
    record, _ = dep.stores[dep.vault.name].get(item["id"])
    assert record["statement"] == "Never book me on flights after 9pm"
    assert not [i for i in _review(dep) if i["kind"] == "conflict"]
    assert not [op for op in dep.memory.wal.ops() if op.record_id == item["id"]]


def test_conflicts__conflict_review__conflict_verdicts_are_the_contracts(dep):
    from pv_memory.core.contract import load_contract

    _pin_request_conflict(dep, "Never book me on flights after 9pm")
    dep.flush(at=LATER + timedelta(minutes=10))
    (conflict,) = [i for i in _review(dep) if i["kind"] == "conflict"]
    tool = next(t for t in load_contract("v1")["tools"] if t["name"] == "memory_verdict")
    assert set(conflict["verdicts"]) == {"approve", "reject", "change", "skip"}
    assert set(conflict["verdicts"]) <= set(tool["inputSchema"]["properties"]["verdict"]["enum"])
    out = _verdict(dep, conflict, "approve")
    dep.flush(at=LATER + timedelta(minutes=20))
    assert out["verdict"] == "approve"
    record, _ = dep.stores[dep.vault.name].get(conflict["record"])
    assert record["statement"] == "Never book me on overnight flights"


def test_recall__context_bootstrap__pending_review_counts_every_kind(dep):
    """memory_context's pending_review counts what memory_review lists: here the template's proposed skill, a pin
    request and a held inference (found in the end-to-end run, 2026-12-08)."""
    before = recall.context(dep.memory, client="claude", now=NOW).to_dict()["pending_review"]
    assert before == len(_review(dep)) == 1  # the template's grocery-logging skill proposal
    dep.remember(claim(statement="Never book me on red-eye flights", pin_request=True, user_quote="Pin this"))
    dep.remember(claim("tea", predicate="likes", statement="Jane likes tea", source_kind="client_inferred",
                       user_quote=None, override_reason="She ordered tea"), ref="r2")
    assert recall.context(dep.memory, client="claude", now=NOW).to_dict()["pending_review"] == 3
