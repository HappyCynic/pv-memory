# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""References: pointers to records another server masters, cited on the items that need them (add-references)."""
import json

import pytest
from conftest import memory_for
from jsonschema import Draft202012Validator
from test_write_path import NOW, claim, only, remember, set_scope

from pv_memory.core import recall, records
from pv_memory.core.contract import load_contract
from pv_memory.storage.backends.obsidian.codec import file_path
from pv_memory.storage.wal import Wal


@pytest.fixture
def mem(vault):
    memory = memory_for(vault)
    memory.wal = Wal()
    return memory

EVENT = {"domain": "calendar", "external_id": "evt-123", "label": "Acme Corp roadmap review"}


def decision(**fields):
    return claim("We decided to ship the roadmap in March", subject="Acme Corp roadmap", predicate="ship_month",
                 value="March", user_quote="we decided to ship it in March", **fields)


def refs(mem):
    return [op.record for op in mem.wal.ops() if op.record.get("type") == "reference"]


def scoped(mem, authorities):
    config = mem.config
    mem.config = lambda name: authorities if name == "authorities" else config(name)


# Claims cite references

def test_write_path__claims_cite_references__reference_created_and_cited(mem):
    item = only(remember(mem, decision(references=[EVENT])))
    (ref,) = refs(mem)
    assert ref["id"].startswith("ref-") and item["references"] == [ref["id"]]
    assert (ref["domain"], ref["external_id"], ref["label"], ref["authority"], ref["status"]) == \
        ("calendar", "evt-123", "Acme Corp roadmap review", "pim-server", "ok")
    assert ref["sensitivity"] == "personal" and ref["gist_ttl_days"] == 1 and "gist" not in ref
    assert mem.index.get(mem.store, item["id"]).item.record["references"] == [ref["id"]]
    assert mem.index.get(mem.store, ref["id"]) is not None  # read-your-writes


def test_write_path__claims_cite_references__existing_reference_reused(mem):
    first, second = remember(mem, decision(references=[EVENT]),
                             claim("Jane Doe presented the roadmap", references=[EVENT]))["items"]
    third = only(remember(mem, claim("Jane Doe owns the roadmap", predicate="owns", value="roadmap",
                                     references=[EVENT, EVENT]), ref="r2"))
    (ref,) = refs(mem)
    assert first["references"] == second["references"] == third["references"] == [ref["id"]]


def test_write_path__claims_cite_references__unreadable_reference_not_reused(mem):
    health = only(remember(mem, decision(sensitivity="health", references=[EVENT])))
    other = only(remember(mem, claim("Jane Doe presented the roadmap", references=[EVENT]), client="chatgpt",
                          ref="r2"))
    assert other["references"] != health["references"]
    by_id = {r["id"]: r for r in refs(mem)}
    assert by_id[other["references"][0]]["sensitivity"] == "personal"
    assert health["references"][0] not in json.dumps(other)


def test_write_path__claims_cite_references__quarantined_item_keeps_its_reference(mem):
    message = {"domain": "email", "external_id": "<msg-1@example.com>", "label": "Jane's note about Fabrikam"}
    item = only(remember(mem, claim("Jane is moving to Fabrikam", source_kind="email", user_quote=None, subject=None,
                                    predicate=None, value=None, references=[message])))
    (ref,) = refs(mem)
    assert item["route"] == "quarantine" and item["references"] == [ref["id"]]
    assert mem.index.get(mem.store, item["id"]).item.record["references"] == [ref["id"]]


# References allowed

def test_write_path__references_allowed__domain_not_allowed(mem):
    item = only(remember(mem, decision(references=[{**EVENT, "domain": "recipes"}])))
    assert item["refused"] is True and item["rule"] == "references_allowed"
    assert "calendar" in item["allowed"] and "recipes" not in item["allowed"]
    assert mem.wal.ops() == []


def test_write_path__references_allowed__another_clients_domain_refused(mem):
    from test_authority import SCOPED

    scoped(mem, SCOPED)
    item = only(remember(mem, decision(references=[{**EVENT, "domain": "calendar-work"}])))
    assert item["rule"] == "references_allowed" and item["allowed"] == ["calendar"]
    assert mem.wal.ops() == []


def test_write_path__references_allowed__scope_without_reference_refused(mem):
    set_scope(mem, "claude", may_write=["semantic", "episodic"])
    item = only(remember(mem, decision(references=[EVENT])))
    assert item["rule"] == "references_allowed" and "does not allow references" in item["message"]
    assert mem.wal.ops() == []


def test_write_path__references_allowed__secret_in_a_reference_refused(mem):
    item = only(remember(mem, decision(references=[{**EVENT, "label": "key sk-ant-api03-" + "a" * 40}])))
    assert item["rule"] == "no_secret" and mem.wal.ops() == []


# References on get only

def test_recall__references_on_get_only__get_includes_references(mem):
    item = only(remember(mem, decision(references=[EVENT])))
    got = recall.get(mem, item["id"], client="claude", include=["references"], now=NOW)
    (ref,) = got["references"]
    assert ref == {"id": item["references"][0], "domain": "calendar", "authority": "pim-server",
                   "label": "Acme Corp roadmap review", "external_id": "evt-123", "status": "ok"}
    assert "external_id" not in json.dumps(got["item"])


def test_recall__references_on_get_only__recall_never_returns_the_external_id(mem):
    item = only(remember(mem, decision(references=[EVENT])))
    for query in ("When do we ship the Acme Corp roadmap?", "Acme Corp roadmap review"):
        result = recall.recall(mem, query, client="claude", now=NOW).to_dict()
        assert "evt-123" not in json.dumps(result)
    result = recall.recall(mem, "When do we ship the Acme Corp roadmap?", client="claude", now=NOW).to_dict()
    (found,) = [i for i in result["items"] if i["id"] == item["id"]]
    assert found["references"] == item["references"]
    searched = recall.search(mem, "Acme Corp roadmap review", client="claude", now=NOW)
    assert "evt-123" not in json.dumps(searched.to_dict())


def test_recall__references_on_get_only__unreadable_reference_withheld(mem):
    item = only(remember(mem, decision(references=[EVENT])))
    ref_id = item["references"][0]
    _relabel(mem, ref_id, "health")  # as if the user relabelled the reference in the vault
    got = recall.get(mem, item["id"], client="chatgpt", include=["references"], now=NOW)
    assert got["references"] == [{"id": ref_id, "found": False}]


def _relabel(mem, record_id, label):
    from pv_memory.core import indexing

    row = mem.index.get(mem.store, record_id)
    indexing.index_record(mem.index, mem.store, {**row.item.record, "sensitivity": label}, row.item.revision,
                          row.authored_by)


# Blocked write offers a reference

def test_authority__blocked_write_offers_a_reference__hint_names_the_reference_alternative(mem):
    item = only(remember(mem, claim("The review is at 9", subject="roadmap review", predicate="event_time",
                                    value="09:00")))
    assert item["stored"] is False and item["authority"]["domain"] == "calendar"
    assert "cite the record in references (domain calendar" in item["authority"]["action"]
    assert mem.wal.ops() == []


def test_authority__blocked_write_offers_a_reference__no_mention_without_reference(mem):
    item = only(remember(mem, claim("The soup recipe needs leeks", subject="soup", predicate="recipe_content",
                                    value="leeks")))
    assert item["authority"]["domain"] == "recipes" and "references" not in item["authority"]["action"]
    set_scope(mem, "claude", may_write=["semantic"])
    item = only(remember(mem, claim("The review is at 9", subject="roadmap review", predicate="event_time",
                                    value="09:00"), ref="r2"))
    assert "references" not in item["authority"]["action"]


# Contract and records

def test_tool_contract__reference_inputs__contract_accepts_references():
    tools = {t["name"]: t for t in load_contract("v1")["tools"]}
    claims = Draft202012Validator(tools["memory_remember"]["inputSchema"]["properties"]["claims"]["items"])
    draft = Draft202012Validator(tools["memory_draft_note"]["inputSchema"])
    get = Draft202012Validator(tools["memory_get"]["inputSchema"])
    assert claims.is_valid(decision(references=[EVENT]))
    assert not claims.is_valid(decision(references=[{"domain": "calendar", "label": "Review"}]))
    assert not claims.is_valid(decision(references=[{**EVENT, "gist": "copied text"}]))
    assert draft.is_valid({"client": "claude", "client_ref": "d1", "body": "x", "source_kind": "transcript",
                           "references": [EVENT]})
    assert get.is_valid({"id": "clm-0123456789", "include": ["references"]})
    assert "references" not in tools["memory_remember"]["inputSchema"]["properties"]["claims"]["items"]["required"]


def test_records__reference_citations__cited_references_validate():
    ref = {"id": "ref-01JB0000EVENT1", "type": "reference", "domain": "calendar", "authority": "pim-server",
           "external_id": "evt-123", "label": "Acme Corp roadmap review", "status": "ok", "sensitivity": "personal"}
    cited = {"id": "clm-01JB0000ROAD01", "type": "semantic", "subject": "acme-corp-roadmap", "predicate": "ship_month",
             "cardinality": "one", "value": "March", "statement": "We ship the roadmap in March",
             "attribution": "user-stated", "trust": "first-party", "valid_from": "2026-12-16",
             "recorded_at": "2026-12-16T10:00:00+00:00", "references": [ref["id"]]}
    assert records.schema_errors(ref) == [] and records.schema_errors(cited) == []
    assert records.schema_errors({**cited, "references": ["evt-123"]}) != []


def test_records__reference_citations__reference_filed_under_its_domain():
    ref = {"id": "ref-01JB0000EVENT1", "type": "reference", "domain": "calendar"}
    assert file_path(ref) == "30-references/calendar/ref-01JB0000EVENT1.md"
    assert file_path(ref, encrypted=True) == "30-references/ref-01JB0000EVENT1.md"
    assert file_path({**ref, "domain": "../outside"}) == "30-references/ref-01JB0000EVENT1.md"


# show-reference-labels (#54)

def _three_from_one_meeting(mem):
    return remember(mem, decision(references=[EVENT]),
                    claim("Jane Doe presented the Acme Corp roadmap", predicate="presented", value="roadmap",
                          references=[EVENT]),
                    claim("Jane Doe owns the Acme Corp roadmap", predicate="owns", value="roadmap",
                          references=[EVENT]))["items"]


def test_recall__reference_table_in_responses__each_reference_listed_once(mem):
    items = _three_from_one_meeting(mem)
    (ref_id,) = {r for i in items for r in i["references"]}
    result = recall.recall(mem, "Acme Corp roadmap", client="claude", now=NOW).to_dict()
    cited = [i for i in result["items"] if i.get("references")]
    assert len(cited) == 3 and all(i["references"] == [ref_id] for i in cited)
    assert result["references"] == {ref_id: {"domain": "calendar", "label": "Acme Corp roadmap review"}}


def test_recall__reference_table_in_responses__external_id_never_returned(mem):
    _three_from_one_meeting(mem)
    responses = [recall.recall(mem, "Acme Corp roadmap", client="claude", now=NOW).to_dict(),
                 recall.search(mem, "Acme Corp roadmap", client="claude", now=NOW).to_dict(),
                 recall.context(mem, client="claude", topic="Acme Corp roadmap", budget_tokens=1000,
                                now=NOW).to_dict()]
    assert all(r.get("references") for r in responses[:2])
    for response in responses:
        assert "evt-123" not in json.dumps(response)


def test_recall__reference_table_in_responses__unreadable_reference_has_no_label(mem):
    (item,) = remember(mem, decision(references=[EVENT]))["items"]
    ref_id = item["references"][0]
    _relabel(mem, ref_id, "health")
    result = recall.recall(mem, "When do we ship the Acme Corp roadmap?", client="chatgpt", now=NOW).to_dict()
    assert result["references"] == {ref_id: {"found": False}}


def test_recall__reference_table_in_responses__table_counts_against_the_budget(mem):
    (item,) = remember(mem, decision(references=[EVENT]))["items"]
    query = "When do we ship the Acme Corp roadmap?"
    full = recall.recall(mem, query, client="claude", now=NOW).to_dict()
    (found,) = [i for i in full["items"] if i["id"] == item["id"]]
    claim_only = recall.tokens(found)
    assert full["budget_used_tokens"] > claim_only  # the table entry was counted
    tight = recall.recall(mem, query, client="claude", budget_tokens=claim_only, now=NOW).to_dict()
    assert item["id"] not in [i["id"] for i in tight["items"]] and tight["left_out"] >= 1
    assert "references" not in tight


def test_tool_contract__reference_fields_described__descriptions_name_references():
    tools = {t["name"]: t for t in load_contract("v1")["tools"]}
    for name in ("memory_recall", "memory_search", "memory_context", "memory_review"):
        assert "references" in tools[name]["description"], name
