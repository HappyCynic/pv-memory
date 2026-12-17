# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Entity aliases: a model proposes, the user decides, and currency joins the names (add-entity-aliases, #45)."""
import json

import pytest
from jsonschema import Draft202012Validator
from test_configuration import NOW, Deployment

from pv_memory.core import canonical, recall, records, writes
from pv_memory.core.contract import load_contract
from pv_memory.storage.backends import open_store
from pv_memory.storage.canonicalizers import Choice

ENTITIES = "10-semantic/entities"


class NearMiss:
    """A stand-in for the cross-encoder: maps "Jon Doe" (and John Doe itself) to john-doe when it exists."""

    name = "near-miss"

    def choose(self, subject, predicate, statement, candidates):
        entity = "john-doe" if subject.lower().startswith(("jon", "john")) and "john-doe" in candidates.entities \
            else None
        key = canonical.predicate_key(predicate)
        return Choice(entity, key if key in candidates.predicates else None)


@pytest.fixture
def dep(tmp_path, vault, monkeypatch):
    d = Deployment(tmp_path, vault, monkeypatch)
    d.memory.canonicalizer = NearMiss()
    return d


def reopen(dep):
    dep.reopen()
    dep.memory.canonicalizer = NearMiss()


def fact(subject, predicate, value, valid_from, cardinality="one", label="personal"):
    return {"statement": f"{subject} {predicate.replace('_', ' ')} {value}", "subject": subject, "predicate": predicate,
            "value": value, "cardinality": cardinality, "valid_from": valid_from, "source_kind": "user_stated",
            "user_quote": f"{subject} {value}", "sensitivity": label}


def remember(dep, *claims, ref="r1"):
    return writes.remember(dep.memory, client="claude", client_ref=ref, claims=list(claims), handle="ctx-claude",
                           now=NOW)["items"]


def alias_items(dep):
    return recall.review(dep.memory, client="claude", kinds=["alias"], limit=10)["items"]


def current(dep, query):  # current-mode recall, statements only
    return [i["statement"] for i in recall.recall(dep.memory, query, client="claude", now=NOW).to_dict()["items"]]


def hub(vault, slug, aliases=(), folder="people"):
    path = vault / ENTITIES / folder / f"{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = "".join(f"  - {a}\n" for a in aliases)
    path.write_text(f"---\naliases:\n{lines}---\n# {slug}\n\nMy notes about them.\n" if aliases
                    else f"# {slug}\n\nMy notes about them.\n", encoding="utf-8")
    return path


def near_miss(dep):
    """John Doe at Acme Corp since January, then a near-miss 'Jon Doe' at Fabrikam since June."""
    (john,) = remember(dep, fact("John Doe", "works_at", "Acme Corp", "2026-01-01"))
    (jon,) = remember(dep, fact("Jon Doe", "works_at", "Fabrikam", "2026-06-01"), ref="r2")
    return john, jon


# Alias match

def test_write_path__alias_match__alias_attaches_the_claim(dep):
    hub(dep.vault, "john-doe", ["Jon Doe"])
    reopen(dep)
    (item,) = remember(dep, fact("Jon Doe", "works_at", "Fabrikam", "2026-06-01"))
    assert dep.memory.index.get(dep.memory.store, item["id"]).item.record["subject"] == "john-doe"
    assert "alias_proposal" not in item and alias_items(dep) == []


# Near-miss proposes, never merges

def test_write_path__near_miss_proposes__near_miss_stored_apart_and_asked(dep):
    _, jon = near_miss(dep)
    assert dep.memory.index.get(dep.memory.store, jon["id"]).item.record["subject"] == "jon-doe"
    assert jon["alias_proposal"].startswith("als-") and "nothing is merged" in jon["alias_message"]
    (item,) = alias_items(dep)
    assert (item["alias"], item["entity"], item["id"]) == ("jon-doe", "john-doe", jon["alias_proposal"])
    # Not merged: both names are current until the user answers.
    assert {"John Doe works at Acme Corp", "Jon Doe works at Fabrikam"} <= set(current(dep, "Where does Doe work?"))


def test_write_path__near_miss_proposes__rejected_pair_not_asked_again(dep):
    near_miss(dep)
    (again,) = remember(dep, fact("Jon Doe", "likes", "chess", "2026-06-02", "many"), ref="r3")
    assert "alias_proposal" not in again and len(alias_items(dep)) == 1  # one pending is enough
    (item,) = alias_items(dep)
    assert dep.verdict(item, "reject")["verdict"] == "reject"
    (later,) = remember(dep, fact("Jon Doe", "likes", "go", "2026-06-03", "many"), ref="r4")
    assert "alias_proposal" not in later and alias_items(dep) == []


# Alias verdict

def test_write_path__alias_verdict__approval_combines_currency(dep):
    hub(dep.vault, "john-doe")
    reopen(dep)
    john, jon = near_miss(dep)
    (item,) = alias_items(dep)
    assert [c["id"] for c in item["claims"]] == [jon["id"]]
    assert dep.verdict(item)["verdict"] == "approve"
    found = current(dep, "Where does John Doe work?")
    assert "Jon Doe works at Fabrikam" in found and "John Doe works at Acme Corp" not in found
    old = dep.memory.index.get(dep.memory.store, john["id"]).item.record
    assert (old["superseded_by"], str(old["valid_to"])) == (jon["id"], "2026-06-01")
    dep.flush()
    note = (dep.vault / ENTITIES / "people" / "john-doe.md").read_text(encoding="utf-8")
    assert "Jon Doe" in note and "My notes about them." in note and alias_items(dep) == []


def test_write_path__alias_verdict__duplicate_marked_merged(dep):
    (older,) = remember(dep, fact("John Doe", "prefers_drink", "tea", "2026-01-01"))
    (newer,) = remember(dep, fact("Jon Doe", "prefers_drink", "Tea", "2026-03-01"), ref="r2")
    (item,) = alias_items(dep)
    dep.verdict(item)
    record = dep.memory.index.get(dep.memory.store, newer["id"]).item.record
    assert record["merged_into"] == older["id"] and record["value"] == "Tea"  # marked, never rewritten
    found = [s for s in current(dep, "What does John Doe drink?") if "tea" in s.lower()]
    assert found == ["John Doe prefers drink tea"]


def test_write_path__alias_verdict__many_value_facts_kept(dep):
    (a,) = remember(dep, fact("John Doe", "likes", "chess", "2026-01-01", "many"))
    (b,) = remember(dep, fact("Jon Doe", "likes", "go", "2026-02-01", "many"), ref="r2")
    (item,) = alias_items(dep)
    dep.verdict(item)
    found = current(dep, "What does Doe like?")
    assert "John Doe likes chess" in found and "Jon Doe likes go" in found
    for claim in (a, b):
        assert "superseded_by" not in dep.memory.index.get(dep.memory.store, claim["id"]).item.record


def test_write_path__alias_verdict__rejection_keeps_them_apart(dep):
    john, jon = near_miss(dep)
    (item,) = alias_items(dep)
    before = {cid: dict(dep.memory.index.get(dep.memory.store, cid).item.record) for cid in (john["id"], jon["id"])}
    dep.verdict(item, "reject")
    for cid, record in before.items():
        assert dep.memory.index.get(dep.memory.store, cid).item.record == record
    assert dep.memory.index.get(dep.memory.store, "john-doe") is None  # no note made
    assert dep.memory.index.get(dep.memory.store, item["id"]).item.record["review"] == "reject"


# Reads and review

def test_recall__currency_across_aliases__alias_written_claim_supersedes(dep):
    remember(dep, fact("John Doe", "works_at", "Acme Corp", "2026-01-01"))
    remember(dep, fact("Jon Doe", "works_at", "Fabrikam", "2026-06-01"), ref="r2")
    dep.flush()
    hub(dep.vault, "john-doe", ["Jon Doe"])  # the user adds the alias by hand, in Obsidian
    reopen(dep)
    found = current(dep, "Where does John Doe work?")
    assert "Jon Doe works at Fabrikam" in found and "John Doe works at Acme Corp" not in found


def test_recall__alias_review_items__alias_proposal_in_review(dep):
    _, jon = near_miss(dep)
    (item,) = alias_items(dep)
    assert item["kind"] == "alias" and "jon-doe" in item["statement"] and "john-doe" in item["statement"]
    assert item["verdicts"] == ["approve", "reject", "skip"] and item["rev"]
    assert item["claims"] == [{"id": jon["id"], "statement": "Jon Doe works at Fabrikam"}]
    work = recall.review(dep.memory, client="claude", kinds=["alias"], limit=10)
    assert json.dumps(work)  # serializable for the tool


# Records, storage and contract

def test_records__entity_and_alias_proposal_records__hub_note_read_as_an_entity(vault):
    hub(vault, "john-doe", ["Jon Doe", "J. Doe"])
    (entity,) = open_store(None, vault).records("entity")
    assert (entity["id"], entity["kind"], entity["name"]) == ("john-doe", "people", "john-doe")
    assert canonical.alias_map([entity]) == {"john-doe": "john-doe", "jon-doe": "john-doe", "j-doe": "john-doe"}
    assert records.schema_errors(entity) == []


def test_records__entity_and_alias_proposal_records__alias_proposal_validates():
    proposal = {"id": "als-01JB0000JOND0E", "type": "alias_proposal", "alias": "jon-doe", "alias_name": "Jon Doe",
                "entity": "john-doe", "claim": "clm-01JB0000JOND0E", "requested_by": "claude",
                "requested_at": "2026-12-17T10:00:00+00:00", "review": "pending", "sensitivity": "personal"}
    assert records.schema_errors(proposal) == []
    assert records.missing_fields({k: v for k, v in proposal.items() if k != "entity"}) == ["entity"]


def test_storage_port__entity_aliases__alias_written_to_the_note(dep):
    hub(dep.vault, "john-doe")
    reopen(dep)
    near_miss(dep)
    (jane,) = remember(dep, fact("Jane Doe", "works_at", "Acme Corp", "2026-01-01"), ref="r3")
    assert "alias_proposal" not in jane  # a different person is not asked about
    (item,) = alias_items(dep)
    dep.verdict(item)
    dep.flush()
    note = (dep.vault / ENTITIES / "people" / "john-doe.md").read_text(encoding="utf-8")
    assert note.startswith("---\naliases: [Jon Doe]\n---\n") and note.endswith("# john-doe\n\nMy notes about them.\n")
    assert "type:" not in note and "id:" not in note


def test_storage_port__entity_aliases__note_created_when_missing(dep):
    near_miss(dep)
    result = dep.verdict(alias_items(dep)[0])
    assert "john-doe" in result["created"]
    dep.flush()
    note = (dep.vault / ENTITIES / "john-doe.md").read_text(encoding="utf-8")
    assert "name: John Doe" in note and "aliases: [Jon Doe]" in note and "sensitivity: personal" in note
    reopen(dep)
    assert dep.memory.index.get(dep.memory.store, "john-doe").item.record["aliases"] == ["Jon Doe"]


def test_tool_contract__alias_review_kind__contract_accepts_the_alias_kind():
    tools = {t["name"]: t for t in load_contract("v1")["tools"]}
    review = Draft202012Validator(tools["memory_review"]["inputSchema"])
    assert review.is_valid({"kinds": ["alias"]}) and not review.is_valid({"kinds": ["aliases"]})
    assert "alias" in tools["memory_review"]["description"]
