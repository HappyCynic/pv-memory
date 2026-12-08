"""Client identity and scopes (ADR-001, ADR-006): self-identified clients, optional credentials, write scopes."""
import asyncio
import json
import logging
import re
import sqlite3
from pathlib import Path

import pytest

from pv_memory.adapters import mcp_server
from pv_memory.core import flush, identity
from pv_memory.core.recall import Refused
from pv_memory.storage.backends import open_store
from pv_memory.storage.system import SystemStore

SECRETS = {"PV_MEMORY_TOKEN_CLAUDE": "claude-secret-0001", "PV_MEMORY_TOKEN_MUSE": "muse-secret-0002"}
SCOPES = {"clients": {
    "claude": {"credential_ref": "PV_MEMORY_TOKEN_CLAUDE", "write_mode": "direct", "may_write": ["semantic"],
               "read_labels": ["general"], "verdicts": True},
    "muse": {"credential_ref": "PV_MEMORY_TOKEN_MUSE", "write_mode": "quarantine", "may_write": ["quarantine"],
             "read_labels": ["general"], "verdicts": False},
    "gemini": {"write_mode": "direct", "may_write": ["semantic"], "read_labels": ["general"], "verdicts": False},
}}


def refused(**kwargs) -> dict:
    with pytest.raises(Refused) as e:
        identity.resolve(SCOPES, environ=kwargs.pop("environ", SECRETS), **kwargs)
    return e.value.refusal.to_dict()


def test_scopes__client_identity__self_identified_client():
    assert identity.resolve(SCOPES, claimed="gemini", bearer=None, environ=SECRETS) == "gemini"


def test_scopes__client_identity__credential_required_when_configured():
    r = refused(claimed="claude", bearer=None)
    assert r["rule"] == "credential_required" and "claude" in r["message"] and r["refused"]
    assert "do not retry" in r["instruction"].lower()


def test_scopes__client_identity__credential_decides_the_client():
    assert identity.resolve(SCOPES, claimed="claude", bearer=SECRETS["PV_MEMORY_TOKEN_MUSE"], environ=SECRETS) == "muse"
    assert identity.resolve(SCOPES, claimed="gemini", bearer=SECRETS["PV_MEMORY_TOKEN_CLAUDE"],
                            environ=SECRETS) == "claude"


def test_scopes__client_identity__unknown_credential_refused():
    assert refused(claimed="gemini", bearer="not-a-configured-secret")["rule"] == "unknown_credential"


def test_scopes__credentials_stay_outside_the_store__secret_read_from_file(tmp_path):
    (tmp_path / "token").write_text("claude-secret-0001\n")
    environ = {"PV_MEMORY_TOKEN_CLAUDE_FILE": str(tmp_path / "token")}
    assert identity.resolve(SCOPES, claimed="claude", bearer="claude-secret-0001", environ=environ) == "claude"


def test_scopes__write_scope__unknown_client_refused():
    with pytest.raises(Refused) as e:
        identity.scope_of(SCOPES, "copilot")
    r = e.value.refusal.to_dict()
    assert r["rule"] == "scope_allows" and set(r["allowed"]) == {"claude", "muse", "gemini"}


# Through the server, over a copy of the template whose scopes bind claude and muse to credentials.

@pytest.fixture
def bound(vault: Path, tmp_path: Path, monkeypatch):
    scopes = vault / "_system/scopes.md"
    text = scopes.read_text()
    for client, ref in (("claude", "PV_MEMORY_TOKEN_CLAUDE"), ("muse", "PV_MEMORY_TOKEN_MUSE")):
        text = re.sub(rf"^  {client}:\n", f"  {client}:\n    credential_ref: {ref}\n", text, count=1, flags=re.MULTILINE)
    scopes.write_text(text)
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    monkeypatch.setenv("PV_MEMORY_CORE_STORE", str(vault))
    monkeypatch.setenv("PV_MEMORY_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(mcp_server, "_memory", None)
    bearer: dict[str, str | None] = {"value": None}
    monkeypatch.setattr(mcp_server, "_headers",
                        lambda ctx: {"Authorization": f"Bearer {bearer['value']}"} if bearer["value"] else None)
    return bearer


def call(name: str, **arguments) -> dict:
    result = asyncio.run(mcp_server.mcp.call_tool(name, arguments))
    return json.loads(result.content[0].text)


def test_scopes__credentials_stay_outside_the_store__missing_secret_reported(bound, monkeypatch, caplog):
    monkeypatch.setenv("PV_MEMORY_TOKEN_MUSE", SECRETS["PV_MEMORY_TOKEN_MUSE"])
    monkeypatch.delenv("PV_MEMORY_TOKEN_CLAUDE", raising=False)
    monkeypatch.delenv("PV_MEMORY_TOKEN_CLAUDE_FILE", raising=False)
    monkeypatch.setattr(mcp_server.mcp, "run", lambda **kwargs: None)
    with caplog.at_level(logging.WARNING, logger="pv_memory.identity"):
        mcp_server.main()
    assert "PV_MEMORY_TOKEN_CLAUDE" in caplog.text and "PV_MEMORY_TOKEN_MUSE" not in caplog.text
    assert call("memory_context", client="claude")["rule"] == "credential_required"
    bound["value"] = "anything"
    assert call("memory_context", client="claude")["rule"] == "unknown_credential"


def test_scopes__handles_follow_identity__borrowed_handle_refused(bound, monkeypatch):
    monkeypatch.setenv("PV_MEMORY_TOKEN_CLAUDE", SECRETS["PV_MEMORY_TOKEN_CLAUDE"])
    bound["value"] = SECRETS["PV_MEMORY_TOKEN_CLAUDE"]
    handle = call("memory_context", client="claude")["handle"]
    assert "abstained" in call("memory_recall", query="Where does Jane work?", handle=handle)
    bound["value"] = None
    assert call("memory_recall", query="Where does Jane work?", handle=handle)["rule"] == "credential_required"


def test_scopes__client_identity__credentials_never_logged(bound, monkeypatch, tmp_path, caplog):
    for ref, value in SECRETS.items():
        monkeypatch.setenv(ref, value)
    bound["value"] = SECRETS["PV_MEMORY_TOKEN_MUSE"]
    with caplog.at_level(logging.DEBUG):
        handle = call("memory_context", client="claude")["handle"]
        call("memory_recall", query="Where does Jane work?", handle=handle)
        bound["value"] = "wrong-secret-9999"
        call("memory_context", client="claude")
        bound["value"] = SECRETS["PV_MEMORY_TOKEN_CLAUDE"]
        stored = call("memory_remember", client="claude", client_ref="r1", claims=[{
            "statement": "Jane works at Acme Corp", "subject": "jane-doe", "predicate": "works_at",
            "value": "Acme Corp", "source_kind": "user_stated", "user_quote": "Jane started at Acme"}])
        assert stored["items"][0]["status"] == "pending_commit"
        memory = mcp_server.memory()
        stores = {memory.store: open_store(None, mcp_server.core_location())}
        system = SystemStore(tmp_path / "mem-system")
        flush.flush(wal=memory.wal, stores=stores, index=memory.index, journal=memory.journal, system=system,
                    core_store=memory.store)
    journal = sqlite3.connect(tmp_path / "data" / "journal.sqlite")
    assert journal.execute("SELECT client FROM handles WHERE handle = ?", (handle,)).fetchone() == ("muse",)
    wal = sqlite3.connect(tmp_path / "data" / "wal.sqlite")
    written = [p.read_text(encoding="utf-8") for p in (tmp_path / "mem-system").rglob("*.jsonl")]
    written += [p.read_text(encoding="utf-8") for p in Path(mcp_server.core_location(), "_system", "activity").glob("*.md")]
    assert any("Acme Corp" in w for w in written)  # the ledger and activity record were written
    dumped = "\n".join([*journal.iterdump(), *wal.iterdump(), *written]) + caplog.text
    for value in (*SECRETS.values(), "wrong-secret-9999"):
        assert value not in dumped
