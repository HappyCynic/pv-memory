# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Configuration through proposals (add-onboarding): read, propose, approve, apply live, and labels as data."""
import json
import re
import shutil
from datetime import UTC, datetime, timedelta

import pytest
from conftest import claim_text, memory_for

from pv_memory.core import configuration, flush, indexing, recall, verdicts
from pv_memory.core.recall import Refused
from pv_memory.storage.backends import open_store
from pv_memory.storage.system import SystemStore
from pv_memory.storage.wal import Wal

NOW = datetime(2026, 12, 11, 15, tzinfo=UTC)
ADD_KIDS = [{"op": "add", "key": "scopes/labels/kids", "value": "About the children."}]


class Deployment:
    def __init__(self, tmp_path, vault, monkeypatch):
        monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
        monkeypatch.setenv("PV_MEMORY_ON_BEHALF_OF", "Jane Doe")
        self.vault = vault
        self.tmp = tmp_path
        self.reopen()

    def reopen(self):
        self.memory = memory_for(self.vault)
        self.memory.wal = getattr(self, "wal", None) or Wal()
        self.wal = self.memory.wal
        self.store = open_store(None, self.vault)
        self.system = SystemStore(self.tmp / "mem-system")

    def propose(self, change=ADD_KIDS, client="claude", quote="Add a kids label"):
        return configuration.propose(self.memory, client=client, handle=f"ctx-{client}", change=change,
                                     user_quote=quote, now=NOW)

    def item(self, proposal_id):
        return next(i for i in recall.review(self.memory, client="claude", limit=10)["items"] if i["id"] == proposal_id)

    def verdict(self, item, verdict="approve", client="claude", change=None):
        return verdicts.verdict(self.memory, client=client, item_id=item["id"], rev=item["rev"], verdict=verdict,
                                change=change, handle=f"ctx-{client}", now=NOW)

    def flush(self, at=NOW + timedelta(minutes=6)):
        return flush.flush(wal=self.wal, stores={self.vault.name: self.store}, index=self.memory.index,
                           journal=self.memory.journal, system=self.system, core_store=self.vault.name, now=at)

    def labels(self):
        return [label["name"] for label in configuration.describe(self.memory, "claude")["labels"]]


@pytest.fixture
def dep(tmp_path, vault, monkeypatch):
    return Deployment(tmp_path, vault, monkeypatch)


def _work_claims(vault, n=3):
    for i in range(n):
        (vault / "10-semantic" / "claims" / f"work{i}.md").write_text(claim_text(
            f"Jane leads project {i}.\n", id=f"clm-01JB0000WRK{i}", predicate="leads", cardinality="many",
            value=f"project {i}", statement=f"Jane leads project {i}", sensitivity="work"), encoding="utf-8")


# Read configuration

def test_configuration__read_configuration__configuration_returned(dep):
    config = configuration.describe(dep.memory, "claude")
    assert {label["name"] for label in config["labels"]} == {"general", "personal", "family", "health", "finance",
                                                             "work"}
    assert all(label["description"] for label in config["labels"])
    assert config["default_label"] == "personal" and len(config["rev"]) == 16
    assert {"claude", "chatgpt", "gemini", "muse", "claude-code"} <= set(config["clients"])
    assert {"email", "calendar", "pantry"} <= set(config["authorities"])


def test_configuration__read_configuration__low_trust_client_refused(dep):
    with pytest.raises(Refused) as e:
        configuration.describe(dep.memory, "muse")
    refusal = e.value.refusal
    assert refusal.rule == "config_not_permitted" and "claude" in refusal.allowed and "muse" not in refusal.allowed


# Propose a change

def test_configuration__propose_a_change__proposal_filed_not_applied(dep):
    filed = dep.propose()
    assert filed["id"].startswith("cfg-") and len(filed["rev"]) == 16 and filed["status"] == "pending_review"
    assert "kids" not in dep.labels()
    assert dep.item(filed["id"])["kind"] == "config_change"


def test_configuration__propose_a_change__invalid_change_refused(dep):
    refused = dep.propose([{"op": "set", "key": "scopes/clients/gemini/read_labels", "value": ["general", "legal"]}])
    assert refused["rule"] == "config_invalid" and "clients/gemini/read_labels" in refused["message"]
    assert "'legal'" in refused["message"] and dep.wal.proposals() == []


def test_configuration__propose_a_change__unknown_key_refused(dep):
    refused = dep.propose([{"op": "set", "key": "authorities/email/master", "value": "pim-server"}])
    assert refused["rule"] == "config_invalid" and "authorities/email" in refused["message"]
    assert "domains" in refused["message"] and dep.wal.proposals() == []
    ok = dep.propose([{"op": "set", "key": "authorities/domains/email/master", "value": "mail-app"}])
    assert "id" in ok


def test_configuration__propose_a_change__missing_quote_refused(dep):
    assert dep.propose(quote="")["rule"] == "has_user_quote" and dep.wal.proposals() == []


# Approval applies the change

def test_configuration__approval_applies_the_change__approved_change_applied(dep):
    filed = dep.propose()
    out = dep.verdict(dep.item(filed["id"]), client="chatgpt")
    assert out["verdict"] == "approve" and "kids" in dep.labels()  # live before the flush
    dep.flush()
    text = (dep.vault / "_system" / "scopes.md").read_text(encoding="utf-8")
    assert "  kids: About the children.\n" in text and "kanbanr" in text  # prose around the block kept
    (row,) = [r for r in dep.system.rows(f"ledger/{(NOW + timedelta(minutes=6)).strftime('%Y-%m')}.jsonl")
              if r.get("configs")]
    assert row["configs"] == [{"config": "scopes", "proposal": filed["id"], "proposed_by": "claude",
                               "approved_by": "chatgpt", "user_quote": "Add a kids label"}]
    assert "kids" in open_store(None, dep.vault).read_config("scopes")["labels"]
    assert dep.wal.proposals() == []


def test_configuration__approval_applies_the_change__stale_revision_refused(dep):
    filed = dep.propose()
    shown = dep.item(filed["id"])
    scopes = dep.memory.config("scopes")
    scopes["labels"]["kids"] = "Children, as the user wrote it by hand."  # the proposal's target changed
    dep.memory.index.put_config(dep.memory.store, "scopes", scopes)
    out = dep.verdict(shown)
    assert out["rule"] == "stale_revision"
    assert dep.memory.config("scopes")["labels"]["kids"] == "Children, as the user wrote it by hand."


def test_configuration__approval_applies_the_change__skipped_proposal_not_applied(dep):
    filed = dep.propose()
    assert dep.verdict(dep.item(filed["id"]), "skip")["status"] == "pending"
    assert "kids" not in dep.labels() and dep.item(filed["id"])
    rejected = dep.verdict(dep.item(filed["id"]), "reject")
    assert rejected["status"] == "closed" and dep.wal.proposals() == [] and "kids" not in dep.labels()


def test_configuration__approval_applies_the_change__changed_version_applied(dep):
    filed = dep.propose()
    revised = json.dumps([{"op": "add", "key": "scopes/labels/children", "value": "About the children."}])
    dep.verdict(dep.item(filed["id"]), "change", change=revised)
    assert "children" in dep.labels() and "kids" not in dep.labels()


# Own-scope changes flagged

def test_configuration__own_scope_changes_flagged__self_widening_flagged(dep):
    filed = dep.propose([{"op": "add", "key": "scopes/clients/chatgpt/read_labels", "value": "health"}],
                        client="chatgpt", quote="Let ChatGPT see health notes")
    item = dep.item(filed["id"])
    assert item["affects_proposer"] is True and "chatgpt" in item["statement"] and "health" in item["statement"]


# Label removal blocked while in use

def test_configuration__label_removal_blocked_while_in_use__removal_refused(dep):
    _work_claims(dep.vault)
    dep.reopen()
    refused = dep.propose([{"op": "remove", "key": "scopes/labels/work"}])
    assert refused["rule"] == "label_in_use" and "3 records" in refused["message"] and "elabel" in refused["message"]


def test_configuration__label_removal_blocked_while_in_use__default_label_protected(dep):
    refused = dep.propose([{"op": "remove", "key": "scopes/labels/personal"}])
    assert refused["rule"] == "label_is_default" and "default" in refused["message"]


def test_configuration__label_removal_blocked_while_in_use__relabel_then_remove(dep):
    _work_claims(dep.vault)
    dep.reopen()
    filed = dep.propose([{"op": "relabel", "from": "work", "to": "personal"}], quote="Move work notes to personal")
    item = dep.item(filed["id"])
    assert all(f"clm-01JB0000WRK{i}" in item["statement"] for i in range(3))
    dep.verdict(item)
    dep.flush()
    removed = dep.propose([{"op": "remove", "key": "scopes/labels/work"}], quote="Remove the work label")
    assert removed.get("rule") is None, removed
    dep.verdict(dep.item(removed["id"]))
    dep.flush(NOW + timedelta(minutes=12))
    assert "work" not in dep.labels()
    claims = {c["id"]: c for c in open_store(None, dep.vault).records("semantic")}
    new = [c for c in claims.values() if c.get("sensitivity") == "personal" and c["value"].startswith("project")]
    assert len(new) == 3 and all(claims[f"clm-01JB0000WRK{i}"]["superseded_by"] for i in range(3))
    returned = recall.recall(dep.memory, "Which projects does Jane lead?", client="claude", now=NOW).to_dict()
    assert {i["id"] for i in returned["items"]} == {c["id"] for c in new}


def test_configuration__label_removal_blocked_while_in_use__other_records_named(dep):
    (dep.vault / "00-pinned" / "pin-01JB0000WORK.md").write_text(
        "---\nid: pin-01JB0000WORK\ntype: pinned\nstatement: No meetings on Fridays\nuser_quote: q\n"
        "pinned_at: 2026-01-01\napproved_by: user\napproved_rev: 0000000000000000\nsensitivity: work\n---\n",
        encoding="utf-8")
    dep.reopen()
    refused = dep.propose([{"op": "relabel", "from": "work", "to": "personal"}])
    assert refused["rule"] == "config_invalid" and "pin-01JB0000WORK" in refused["message"]


# Live configuration

def test_configuration__live_configuration__approved_scope_change_live(dep):
    _work_claims(dep.vault, 1)
    dep.reopen()
    assert recall.get(dep.memory, "clm-01JB0000WRK0", client="claude", now=NOW)["found"] is False
    filed = dep.propose([{"op": "add", "key": "scopes/clients/claude/read_labels", "value": "work"}],
                        quote="Let Claude see work notes")
    dep.verdict(dep.item(filed["id"]))
    assert recall.get(dep.memory, "clm-01JB0000WRK0", client="claude", now=NOW)["found"] is True


def test_configuration__live_configuration__broken_hand_edit_ignored(dep):
    store = open_store(None, dep.vault)
    indexing.update(dep.memory.index, dep.memory.store, store)  # baseline cursor
    path = dep.vault / "_system" / "scopes.md"
    path.write_text(re.sub(r"(  gemini:\n(?:    .*\n)*?    read_labels: \[)", r"\1legal, ", path.read_text(),
                           count=1), encoding="utf-8")
    run = indexing.update(dep.memory.index, dep.memory.store, store)
    assert [(s.rule, s.record_id) for s in run.skipped] == [("config_invalid", "config:scopes")]
    assert "clients/gemini/read_labels" in run.skipped[0].detail
    assert "legal" not in dep.memory.config("scopes")["clients"]["gemini"]["read_labels"]  # last valid kept
    from pv_memory.core.preflight import check_store
    assert any(f.rule == "config_invalid" and "clients/gemini/read_labels" in f.location
               for f in check_store(None, dep.vault))


def test_configuration__config_conflict__hand_edit_to_the_same_key_held(dep):
    filed = dep.propose([{"op": "set", "key": "scopes/clients/gemini/read_labels", "value": ["general"]}],
                        quote="Gemini sees only general notes")
    dep.verdict(dep.item(filed["id"]))
    path = dep.vault / "_system" / "scopes.md"
    path.write_text(re.sub(r"(  gemini:\n(?:    .*\n)*?    read_labels: )\[[^\]]*\]", r"\1[general, family]",
                           path.read_text(), count=1), encoding="utf-8")
    done = dep.flush()
    assert done.stores[0].held and any(c.field.startswith("clients.gemini") for c in dep.wal.conflicts())
    assert "[general, family]" in path.read_text()


# Contract and review

def test_tool_contract__configuration_tools__tools_added():
    from pv_memory.core.contract import load_contract

    tools = {t["name"]: t for t in load_contract("v1")["tools"]}
    assert len(tools) == 16
    assert tools["memory_config"]["annotations"]["readOnlyHint"] is True
    assert tools["memory_configure"]["annotations"]["readOnlyHint"] is False
    assert all("handle" in tools[n]["inputSchema"]["required"] for n in ("memory_config", "memory_configure"))


def test_tool_contract__configuration_tools__descriptions_carry_the_approval_rule():
    from pv_memory.core.contract import load_contract

    tools = {t["name"]: t for t in load_contract("v1")["tools"]}
    text = tools["memory_configure"]["description"]
    assert "memory_review" in text and "never applies a change by itself" in text


def test_tool_contract__configuration_review_items__config_change_in_review(dep):
    filed = dep.propose()
    items = recall.review(dep.memory, client="claude", kinds=["config_change"], limit=10)["items"]
    (item,) = [i for i in items if i["id"] == filed["id"]]
    assert item["kind"] == "config_change" and len(item["rev"]) == 16 and "kids" in item["statement"]
    assert item["user_quote"] == "Add a kids label" and item["verdicts"] == ["approve", "change", "reject", "skip"]


def test_recall__review_queue__configuration_proposals_after_pin_requests(dep):
    from pv_memory.core import writes

    writes.remember(dep.memory, client="claude", client_ref="p1", claims=[{
        "statement": "Never book red-eyes", "pin_request": True, "source_kind": "user_stated",
        "user_quote": "Pin this"}], handle="ctx-claude", now=NOW)
    dep.propose()
    kinds = [i["kind"] for i in recall.review(dep.memory, client="claude", limit=10)["items"]]
    assert kinds == ["pin_request", "config_change"]


def test_configuration__shipped__copy_of_template_unchanged(tmp_path):
    """The template's own scopes config is untouched by these tests (they work on copies)."""
    shutil.copytree("vault-templates/mem-core", tmp_path / "copy")
    assert open_store(None, tmp_path / "copy").read_config("scopes")["default_label"] == "personal"


def test_configuration__approval_applies_the_change__other_proposals_stay_current(dep):
    """Found in the end-to-end run (2026-12-11): approving one proposal must not make another, touching other
    keys, stale."""
    kids = dep.propose()
    work = dep.propose([{"op": "add", "key": "scopes/clients/claude-code/read_labels", "value": "work"}],
                       quote="let claude-code read work notes")
    shown = {i["id"]: i for i in recall.review(dep.memory, client="claude", limit=10)["items"]}
    dep.verdict(shown[kids["id"]])
    second = dep.verdict(shown[work["id"]])
    assert second.get("rule") is None, second
    assert "work" in dep.memory.config("scopes")["clients"]["claude-code"]["read_labels"]
    same_key = dep.propose([{"op": "add", "key": "scopes/labels/kids", "value": "Children."}])  # now already set
    assert same_key["rule"] == "config_invalid"


def test_configuration__label_removal_blocked_while_in_use__relabel_listed_claims(dep):
    """Found in the live onboarding test (2026-12-11): moving single facts to another label."""
    _work_claims(dep.vault)
    dep.reopen()
    filed = dep.propose([{"op": "relabel", "from": "work", "to": "personal", "records": ["clm-01JB0000WRK1"]}],
                        quote="Only project 1 is personal")
    item = dep.item(filed["id"])
    assert "relabel 1 records" in item["statement"] and "clm-01JB0000WRK1" in item["statement"]
    dep.verdict(item)
    labels = {r.item.record_id: r.item.record.get("sensitivity") for r in dep.memory.index.rows(dep.memory.store)}
    moved = [rid for rid, label in labels.items() if label == "personal" and rid.startswith("clm-")
             and dep.memory.index.get(dep.memory.store, rid).item.record.get("value") == "project 1"]
    assert len(moved) == 1
    assert dep.memory.index.get(dep.memory.store, "clm-01JB0000WRK0").item.record.get("superseded_by") is None
    bad = dep.propose([{"op": "relabel", "from": "work", "to": "personal", "records": ["clm-NOT-THERE"]}])
    assert bad["rule"] == "config_invalid" and "clm-NOT-THERE" in bad["message"]


def test_configuration__config_conflict__removed_client_leaves_no_empty_entry(dep):
    """Found in the live onboarding test (2026-12-11): renaming a client (add the new one, remove the old) left
    `claude: {}` in the vault, which made the scopes config invalid, and the flusher indexed it unchecked."""
    old = dep.memory.config("scopes")["clients"]["claude"]
    filed = dep.propose([{"op": "set", "key": "scopes/clients/claude-personal", "value": old},
                         {"op": "remove", "key": "scopes/clients/claude"}], quote="Rename claude to claude-personal")
    dep.verdict(dep.item(filed["id"]))
    dep.flush()
    stored = open_store(None, dep.vault).read_config("scopes")
    assert "claude" not in stored["clients"] and stored["clients"]["claude-personal"]["write_mode"] == "direct"
    assert "claude" not in dep.memory.config("scopes")["clients"]
    text = (dep.vault / "_system" / "scopes.md").read_text(encoding="utf-8")
    assert "claude: {}" not in text and "  claude-personal:\n" in text
    assert "    read_labels: [general, personal, family, health, finance]\n" in text  # new lists written inline


def test_configuration__config_conflict__invalid_merge_held(dep, monkeypatch):
    from pv_memory.core import conflicts as conflict_module

    filed = dep.propose()
    dep.verdict(dep.item(filed["id"]))
    real = conflict_module.compare_config
    monkeypatch.setattr(conflict_module, "compare_config", lambda b, o, c: (
        {**real(b, o, c)[0], "clients": {"broken": {}}}, ()))
    done = dep.flush()
    assert done.stores[0].held and "kids" not in open_store(None, dep.vault).read_config("scopes")["labels"]


def test_configuration__domain_clients_are_configured_clients__unknown_client_refused(dep):
    refused = dep.propose([{"op": "set", "key": "authorities/domains/calendar/clients", "value": ["claude-wrok"]}])
    assert refused["rule"] == "config_invalid" and "authorities/domains/calendar/clients" in refused["message"]
    assert "claude-wrok" in refused["message"] and dep.wal.proposals() == []
    ok = dep.propose([{"op": "set", "key": "authorities/domains/calendar/clients", "value": ["claude"]}])
    assert ok.get("refused") is None and ok["status"] == "pending_review"


# refine-agent-guidance (#29, #40)

def test_configuration__relabel_statement_per_operation__two_relabels_into_one_label(dep):
    _work_claims(dep.vault, n=2)
    (dep.vault / "10-semantic" / "claims" / "fin.md").write_text(claim_text(
        "Jane leads the budget.\n", id="clm-01JB0000FIN0", predicate="leads", cardinality="many", value="budget",
        statement="Jane leads the budget", sensitivity="finance"), encoding="utf-8")
    dep.reopen()
    filed = dep.propose([{"op": "relabel", "from": "work", "to": "personal"},
                         {"op": "relabel", "from": "finance", "to": "personal"}], quote="Make these personal")
    statement = dep.item(filed["id"])["statement"]
    work, finance = statement.split("; ")
    assert work.startswith("relabel 2 records from work to personal") and "clm-01JB0000FIN0" not in work
    assert finance == "relabel 1 records from finance to personal: clm-01JB0000FIN0"
    dep.verdict(dep.item(filed["id"]))
    moved = [r for r in dep.memory.index.rows(dep.memory.store) if r.item.record.get("sensitivity") == "personal"
             and r.item.record.get("predicate") == "leads"]
    assert len(moved) == 3


def test_configuration__unknown_keys_show_a_valid_path__missing_map_level_suggested(dep):
    for key in ("authorities/x/master", "authority/authorities/x/master"):
        refused = dep.propose([{"op": "set", "key": key, "value": "pim-server"}])
        assert refused["rule"] == "config_invalid" and "did you mean authorities/domains/x/master?" in \
            refused["message"], refused


def test_configuration__unknown_keys_show_a_valid_path__example_key_otherwise(dep):
    refused = dep.propose([{"op": "set", "key": "policies/nonsense", "value": 1}])
    assert refused["rule"] == "config_invalid" and "for example policies/recall/budget_tokens" in refused["message"]
    guide = configuration.describe(dep.memory, "claude")["onboarding_guide"]
    for example in ("scopes/labels/kids", "scopes/clients/<client>/built_in_memory", "authorities/domains/<domain>",
                    "policies/recall/budget_tokens"):
        assert example in guide
