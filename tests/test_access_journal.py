# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The access journal survives its data volume: drained to mem-system, rebuilt from it (rebuild-access-journal)."""
import shutil
import subprocess
from datetime import UTC, datetime

from conftest import claim_text, memory_for

from pv_memory.core import recall
from pv_memory.core.flush import drain_journal, rebuild_journal
from pv_memory.jobs import scheduler
from pv_memory.storage.journal import Journal
from pv_memory.storage.system import SystemStore

DAY = datetime(2026, 11, 20, 15, tzinfo=UTC).timestamp()
KINDS = ("used", "confirmed", "retrieved", "wrong", "contradicted", "reviewed")


def _history(journal):
    journal.record("mem-core", ["clm-a", "clm-b"], "retrieved", DAY, "claude")
    journal.record("mem-core", ["clm-a"], "used", DAY + 60, "claude")
    journal.record("mem-core", ["clm-b"], "wrong", DAY + 120, "chatgpt")
    journal.note("mem-core", ["clm-b"], "wrong", DAY + 120, "chatgpt", "Jane left Acme in June")
    journal.record("mem-core", ["clm-a"], "confirmed", DAY + 86400, "claude")  # the next day


def _state(journal):
    return {rid: ({k: journal.times("mem-core", rid, [k]) for k in KINDS}, journal.notes_for("mem-core", rid))
            for rid in ("clm-a", "clm-b")}, journal.latest("mem-core", KINDS)


def test_access_journal__journal_copied__notes_drained_beside_events(tmp_path):
    journal, system = Journal(tmp_path / "journal.sqlite"), SystemStore(tmp_path / "mem-system")
    _history(journal)
    assert drain_journal(journal, system) == 6
    assert drain_journal(journal, system) == 0  # each line once
    (note,) = system.rows("journal/notes/2026-11-20.jsonl")
    assert (note["record_id"], note["note"]) == ("clm-b", "Jane left Acme in June")
    assert len(system.rows("journal/2026-11-20.jsonl")) == 4 and len(system.rows("journal/2026-11-21.jsonl")) == 1
    assert journal.system_counts() == (5, 1)


def test_access_journal__rebuilt__lost_journal_rebuilt(tmp_path, vault):
    path, system = tmp_path / "journal.sqlite", SystemStore(tmp_path / "mem-system")
    for i in "ab":
        (vault / "10-semantic" / "claims" / f"{i}.md").write_text(claim_text(
            f"Jane likes {i}.\n", id=f"clm-{i}", predicate="likes", cardinality="many", value=i,
            statement=f"Jane likes tea {i}"), encoding="utf-8")
    old = Journal(path)
    _history(old)
    drain_journal(old, system)
    before = _state(old)
    memory = memory_for(vault)
    memory.journal = old
    now = datetime.fromtimestamp(DAY + 2 * 86400, UTC)
    ranked = [i["id"] for i in recall.recall(memory, "Jane likes tea", client="claude", now=now).items]
    assert ranked == ["clm-a", "clm-b"]  # clm-a was used and confirmed; clm-b was marked wrong
    old.close()
    path.unlink()  # the data volume is gone
    memory = memory_for(vault)
    memory.journal = Journal(path)
    scheduler.start(memory, system)
    assert _state(memory.journal) == before
    assert [i["id"] for i in recall.recall(memory, "Jane likes tea", client="claude", now=now).items] == ranked


def test_access_journal__rebuilt__undrained_events_kept(tmp_path):
    path, system = tmp_path / "journal.sqlite", SystemStore(tmp_path / "mem-system")
    old = Journal(path)
    _history(old)
    drain_journal(old, system)
    old.close()
    path.unlink()
    journal = Journal(path)
    journal.record("mem-core", ["clm-a"], "used", DAY + 2 * 86400, "claude")  # the server, before the scheduler
    rebuilt = rebuild_journal(journal, system)
    assert (rebuilt.events, rebuilt.notes) == (5, 1)
    assert journal.times("mem-core", "clm-a", ["used"]) == [DAY + 2 * 86400, DAY + 60]
    assert drain_journal(journal, system) == 1  # only the new use; nothing restored is drained again
    assert len(system.journal_lines()) == 6 and journal.system_counts() == (6, 1)
    assert rebuild_journal(journal, system) is None  # now current
    forced = rebuild_journal(journal, system, force=True)  # a rebuild of a current journal changes nothing
    assert (forced.events, forced.notes) == (6, 1) and len(journal.times("mem-core", "clm-a", ["used"])) == 2


def test_access_journal__rebuilt__current_journal_left_alone(tmp_path):
    journal, system = Journal(tmp_path / "journal.sqlite"), SystemStore(tmp_path / "mem-system")
    _history(journal)
    drain_journal(journal, system)
    assert rebuild_journal(journal, system) is None
    journal.record("mem-core", ["clm-a"], "used", DAY + 3600, "claude")  # undrained: still not behind
    assert rebuild_journal(journal, system) is None


def test_access_journal__rebuilt__journal_from_before_upgrade(tmp_path):
    """A journal.sqlite written before rebuilds existed: its rowid mark becomes per-row flags."""
    import sqlite3

    path = tmp_path / "journal.sqlite"
    db = sqlite3.connect(path)
    db.executescript("CREATE TABLE events (at REAL NOT NULL, store TEXT NOT NULL, record_id TEXT NOT NULL, "
                     "kind TEXT NOT NULL, client TEXT); CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
                     "CREATE TABLE notes (at REAL NOT NULL, store TEXT NOT NULL, record_id TEXT NOT NULL, kind TEXT "
                     "NOT NULL, client TEXT, note TEXT NOT NULL);")
    db.executemany("INSERT INTO events VALUES (?, 'mem-core', 'clm-a', 'used', 'claude')", [(DAY,), (DAY + 1,)])
    db.execute("INSERT INTO meta VALUES ('drained', '1')")
    db.commit()
    db.close()
    journal = Journal(path)
    events, _ = journal.undrained()
    assert [e["at"] for e in events] == [DAY + 1]


def test_access_journal__cloned__missing_store_cloned(tmp_path):
    remote = tmp_path / "backup.git"
    subprocess.run(["git", "init", "--quiet", "--bare", "-b", "main", str(remote)], check=True)
    system = SystemStore(tmp_path / "mem-system", remote=str(remote))
    journal = Journal(tmp_path / "journal.sqlite")
    _history(journal)
    drain_journal(journal, system)
    assert system.commit("pv-memory: flush")
    journal.close()
    shutil.rmtree(tmp_path / "mem-system")  # the data volume is gone, the backup is not
    (tmp_path / "journal.sqlite").unlink()
    fresh = SystemStore(tmp_path / "mem-system", remote=str(remote))
    rebuilt = rebuild_journal(Journal(tmp_path / "journal.sqlite"), fresh)
    assert (tmp_path / "mem-system" / ".git").is_dir() and (rebuilt.events, rebuilt.notes) == (5, 1)
    # An empty or unreachable remote still leaves a working store.
    empty = SystemStore(tmp_path / "other", remote=str(tmp_path / "missing.git"))
    assert empty.ensure() and (tmp_path / "other" / ".git").is_dir()
