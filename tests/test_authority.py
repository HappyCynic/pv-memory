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
