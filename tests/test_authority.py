# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Authority hints: mastered domains answer with a pointer to their master, and the registry reloads from the feed."""
import os
import re
from datetime import UTC, datetime

from conftest import claim_text

from pv_memory.core import recall
from pv_memory.core.authority import Registry
from pv_memory.core.recall import Memory
from pv_memory.core.sync import Watch
from pv_memory.jobs import watcher
from pv_memory.storage.index import Index
from pv_memory.storage.journal import Journal

NOW = datetime(2026, 11, 13, 12, tzinfo=UTC)
REMINDERS = re.compile(r"  reminders:\n(?:    .*\n)+")


def test_authority__authority_hints__pantry_question(vault, monkeypatch):
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    (vault / "10-semantic" / "claims" / "milk.md").write_text(claim_text(
        "Milk is in stock.\n", id="clm-01JB0000MILK", subject="'[[pantry]]'", predicate="in_stock", value="milk",
        statement="Milk is in the pantry", cardinality="many"), encoding="utf-8")
    watch = Watch(None, [vault], Index())
    watcher.poll(watch)
    result = recall.recall(Memory(watch.index, Journal(), store=vault.name), "What is in the pantry?",
                           client="claude", now=NOW)
    (hint,) = result.authority_hints
    assert hint["server"] == "inventory-server" and "stock_list" in hint["action"]
    assert result.items == [] and result.abstained


def test_authority__registry_reload__new_domain_added(vault, monkeypatch):
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    config = vault / "_system" / "authorities.md"
    seeded = config.read_text(encoding="utf-8")
    config.write_text(REMINDERS.sub("", seeded), encoding="utf-8")
    watch = Watch(None, [vault], Index())
    watcher.poll(watch)
    memory = Memory(watch.index, Journal(), store=vault.name)
    query = "What reminders are due this week?"
    assert recall.recall(memory, query, client="claude", now=NOW).authority_hints == []

    config.write_text(seeded, encoding="utf-8")
    mtime = config.stat().st_mtime + 5
    os.utime(config, (mtime, mtime))
    watcher.poll(watch)
    (hint,) = recall.recall(memory, query, client="claude", now=NOW).authority_hints
    assert hint["domain"] == "reminders" and hint["server"] == "reminders-app"


def test_authority__registry_reload__invalid_edit_keeps_last_good(vault, monkeypatch, caplog):
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    config = vault / "_system" / "authorities.md"
    watch = Watch(None, [vault], Index())
    watcher.poll(watch)
    config.write_text(config.read_text().replace("    master: inventory-server\n", ""), encoding="utf-8")
    mtime = config.stat().st_mtime + 5
    os.utime(config, (mtime, mtime))
    watcher.poll(watch)
    assert watch.index.config(vault.name, "authorities")["domains"]["pantry"]["master"] == "inventory-server"
    assert any("config:authorities" in r.getMessage() and "config_invalid" in r.getMessage() for r in caplog.records)


def test_authority__authority_hints__keywords_and_names():
    registry = Registry.from_config({"domains": {
        "calendar": {"master": "pim-server", "read_tools": ["calendar_list_events"], "memory_may_store": [],
                     "blocked_predicates": ["event_time"], "keywords": ["appointment", "meeting"]},
        "recipes": {"master": "recipe-app", "memory_may_store": ["preference"], "blocked_predicates": [],
                    "notes": "Link recipes by name only."}}})
    assert [d.name for d in registry.classify("When is my dentist appointment?")] == ["calendar"]
    assert [d.name for d in registry.classify("Show me the lasagna recipe")] == ["recipes"]
    assert registry.classify("Where does Jane work?") == []
    assert registry.hints("any recipes for dinner?")[0].action == "Link recipes by name only."
    assert registry.blocked_predicates == {"event_time"}


# Client-scoped domains (#38) and notes (#39)

SCOPED = {"domains": {
    "calendar": {"master": "pim-server", "read_tools": ["calendar_list_events"], "keywords": ["meeting"],
                 "memory_may_store": ["reference"], "blocked_predicates": ["event_time"], "clients": ["claude"]},
    "calendar-work": {"master": "work-server", "read_tools": ["outlook_calendar_search"], "keywords": ["meeting"],
                      "memory_may_store": ["reference"], "blocked_predicates": ["event_time"],
                      "clients": ["claude-work"]},
    "pantry": {"master": "inventory-server", "read_tools": ["stock_list"], "memory_may_store": [],
               "blocked_predicates": ["in_stock"]},
    "contacts": {"master": "pim-server", "read_tools": ["contacts_search"], "keywords": ["colleague"],
                 "memory_may_store": [], "blocked_predicates": [],
                 "notes": "Holds frequent contacts only; for anyone else, look up the company directory."},
}}


def test_authority__client_scoped_domains__work_client_sees_only_its_calendar():
    registry = Registry.from_config(SCOPED)
    work = registry.for_client("claude-work")
    assert [h.domain for h in work.hints("When is my next meeting?")] == ["calendar-work"]
    assert work.hints("When is my next meeting?")[0].server == "work-server"
    names = [e["domain"] for e in work.summary()]
    assert "calendar-work" in names and "calendar" not in names
    assert [h.domain for h in registry.for_client("claude").hints("next meeting")] == ["calendar"]


def test_authority__client_scoped_domains__unscoped_domain_applies_to_everyone():
    registry = Registry.from_config(SCOPED)
    for client in ("claude", "claude-work", "muse"):
        assert [h.domain for h in registry.for_client(client).hints("What is in the pantry?")] == ["pantry"]
    assert registry.blocked_predicates >= {"event_time", "in_stock"}  # blocking stays global


def test_authority__hint__notes_included_with_read_tools():
    registry = Registry.from_config(SCOPED)
    (hint,) = registry.hints("Who is my colleague Jane Doe?")
    assert hint.action.startswith("Call pim-server (contacts_search)")
    assert hint.action.endswith("for anyone else, look up the company directory.")
    (entry,) = [e for e in registry.summary() if e["domain"] == "contacts"]
    assert entry["notes"].startswith("Holds frequent contacts only")


def test_authority__blocked_write__two_hints_returned(vault, monkeypatch):
    from conftest import memory_for

    from pv_memory.core import writes
    from pv_memory.storage.wal import Wal

    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    both = {"domains": {name: {**entry, "clients": None} for name, entry in SCOPED["domains"].items()}}
    memory = memory_for(vault)
    memory.wal = Wal()
    memory.config = lambda name, _c=memory.config: both if name == "authorities" else _c(name)
    item = writes.remember(memory, client="claude", client_ref="r1", handle="ctx-claude", now=NOW, claims=[{
        "statement": "The standup is at 9", "subject": "standup", "predicate": "event_time", "value": "09:00",
        "source_kind": "user_stated", "user_quote": "standup is at 9"}])["items"][0]
    assert item["stored"] is False
    assert {h["server"] for h in item["authorities"]} == {"pim-server", "work-server"}
    assert item["authority"] == item["authorities"][0] and memory.wal.ops() == []
