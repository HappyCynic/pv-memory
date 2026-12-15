# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Access (ADR-020): bearer tokens from the server config file, each allowing a set of client names."""
import hashlib
import json

import pytest
import yaml

from pv_memory.core import access
from pv_memory.core.access import ConfigError

H1, H2 = "a" * 64, "b" * 64


def config(*tokens):
    return {"tokens": [dict(t) for t in tokens]}


def tok(label="portal", sha256=H1, clients=("claude",)):
    return {"label": label, "sha256": sha256, "clients": list(clients)}


def test_access__token_configuration__example_file_validates():
    table = access.load("config/pv-memory.example.yaml")
    assert [t.label for t in table.tokens] == ["shared-gateway", "laptop"]


def test_access__token_configuration__missing_file_refused(tmp_path, monkeypatch):
    missing = tmp_path / "nowhere.yaml"
    monkeypatch.setenv("PV_MEMORY_CONFIG", str(missing))
    with pytest.raises(ConfigError) as e:
        access.load()
    assert str(missing) in str(e.value) and "PV_MEMORY_CONFIG" in str(e.value)


@pytest.mark.parametrize(("tokens", "named"), [
    ([tok(sha256="a" * 63)], ("'portal'", "sha256")),
    ([tok(), tok(sha256=H2)], ("'portal'", "label")),
    ([tok(clients=())], ("'portal'", "clients")),
    ([tok(), tok(label="other")], ("'other'", "sha256")),
])
def test_access__token_configuration__invalid_entry_refused(tokens, named):
    with pytest.raises(ConfigError) as e:
        access.parse(config(*tokens))
    assert all(part in str(e.value) for part in named), str(e.value)


def test_access__token_configuration__no_token_refused(tmp_path):
    for data in ({"tokens": []}, {}, None):
        (tmp_path / "c.yaml").write_text(yaml.safe_dump(data))
        with pytest.raises(ConfigError):
            access.load(tmp_path / "c.yaml")


def test_access__token_configuration__unknown_client_reported():
    table = access.parse(config(tok(clients=("claude", "copilot"))))
    assert table.unknown_clients({"clients": {"claude": {}}}) == [("portal", "copilot")]


def test_access__token_configuration__lookup_by_hash():
    token = "correct-horse-battery-staple"
    table = access.parse(config(tok(sha256=hashlib.sha256(token.encode()).hexdigest(), clients=("claude", "muse"))))
    found = table.resolve(token)
    assert found is not None and found.label == "portal" and found.clients == {"claude", "muse"}
    assert table.resolve("wrong") is None and table.resolve(None) is None and table.resolve("") is None
    assert token not in repr(found) and H1 not in repr(found)


def test_access__token_generation_command__generate_a_token(capsys, monkeypatch, tmp_path):
    from pv_memory.adapters.cli import main

    monkeypatch.setenv("PV_MEMORY_CONFIG", str(tmp_path / "absent.yaml"))  # never read
    assert main(["hash-token"]) == 0
    lines = dict(line.split(": ", 1) for line in capsys.readouterr().out.splitlines())
    assert set(lines) == {"token", "sha256"} and len(lines["token"]) >= 43
    assert lines["sha256"] == hashlib.sha256(lines["token"].encode()).hexdigest()
    assert main(["hash-token"]) == 0
    assert capsys.readouterr().out.splitlines()[0] != f"token: {lines['token']}"


# Through the HTTP app: the bearer middleware, /healthz and startup.

GOOD = "good-token-for-tests"
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


@pytest.fixture
def http(vault, tmp_path, monkeypatch):
    from starlette.testclient import TestClient

    from pv_memory.adapters import mcp_server

    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    monkeypatch.setenv("PV_MEMORY_CORE_STORE", str(vault))
    monkeypatch.setenv("PV_MEMORY_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(mcp_server, "_memory", None)
    monkeypatch.setattr(mcp_server, "_tokens", None)
    tokens = access.parse(config(tok(sha256=access.hash_token(GOOD), clients=("claude-code",))))
    with TestClient(mcp_server.app(tokens, host="0.0.0.0"), base_url="http://localhost") as client:
        yield client


def rpc(client, method, params=None, token=None, scheme="Bearer"):
    headers = dict(MCP_HEADERS)
    if token is not None:
        headers["Authorization"] = f"{scheme} {token}"
    return client.post("/mcp", headers=headers,
                       json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})


def tool(http_client, name, token=GOOD, **arguments):
    response = rpc(http_client, "tools/call", {"name": name, "arguments": arguments}, token=token)
    assert response.status_code == 200, response.text
    return json.loads(response.json()["result"]["content"][0]["text"])


def test_access__bearer_token_authentication__no_token(http):
    response = rpc(http, "tools/list")
    assert response.status_code == 401 and response.json() == {"error": "unauthorized"}
    assert response.headers["www-authenticate"] == 'Bearer realm="pv-memory"'


def test_access__bearer_token_authentication__wrong_scheme_or_unknown_token(http):
    assert rpc(http, "tools/list", token="abc", scheme="Basic").status_code == 401
    assert rpc(http, "tools/list", token="not-a-configured-token").status_code == 401
    assert rpc(http, "tools/list", token="").status_code == 401


def test_access__bearer_token_authentication__configured_token_accepted(http):
    assert rpc(http, "tools/list", token=GOOD).status_code == 200
    ctx = tool(http, "memory_context", client="claude-code")
    assert ctx["handle"].startswith("ctx-")
    assert tool(http, "memory_context", client="claude")["rule"] == "token_allows_client"


def test_access__bearer_token_authentication__tokens_never_logged(http, tmp_path, caplog):
    import logging
    import sqlite3

    with caplog.at_level(logging.DEBUG):
        rpc(http, "tools/list", token="wrong-token-9999")
        handle = tool(http, "memory_context", client="claude-code")["handle"]
        refusal = tool(http, "memory_context", client="claude")
        tool(http, "memory_remember", client="claude-code", client_ref="r1", handle=handle, claims=[{
            "statement": "Jane works at Acme Corp", "subject": "jane-doe", "predicate": "works_at",
            "value": "Acme Corp", "source_kind": "user_stated", "user_quote": "Jane started at Acme"}])
    dumped = [caplog.text, json.dumps(refusal)]
    for name in ("journal.sqlite", "wal.sqlite", "index.sqlite"):
        dumped += list(sqlite3.connect(tmp_path / "data" / name).iterdump())
    text = "\n".join(dumped)
    for secret in (GOOD, access.hash_token(GOOD), "wrong-token-9999", access.hash_token("wrong-token-9999")):
        assert secret not in text


def test_access__health_endpoint__unauthenticated_health_check(http):
    for headers in ({}, {"Authorization": "Bearer not-a-configured-token"}, {"Authorization": f"Bearer {GOOD}"}):
        response = http.get("/healthz", headers=headers)
        assert response.status_code == 200 and response.json() == {"status": "ok"}
    assert http.post("/healthz").status_code == 401  # only GET is open


def test_access__token_configuration__startup_refused_without_config(tmp_path, monkeypatch):
    import uvicorn

    from pv_memory.adapters import mcp_server

    monkeypatch.setenv("PV_MEMORY_CONFIG", str(tmp_path / "missing.yaml"))
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: pytest.fail("served without a config"))
    with pytest.raises(SystemExit) as e:
        mcp_server.main()
    assert "missing.yaml" in str(e.value.code)


def test_access__token_configuration__unknown_client_reported_at_startup(vault, tmp_path, monkeypatch, caplog):
    import logging

    import uvicorn

    from pv_memory.adapters import mcp_server

    (tmp_path / "pv-memory.yaml").write_text(yaml.safe_dump(config(tok(clients=("claude", "copilot")))))
    monkeypatch.setenv("PV_MEMORY_CONFIG", str(tmp_path / "pv-memory.yaml"))
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    monkeypatch.setenv("PV_MEMORY_CORE_STORE", str(vault))
    monkeypatch.setattr(mcp_server, "_memory", None)
    served = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: served.append(kwargs))
    with caplog.at_level(logging.WARNING, logger="pv_memory.server"):
        mcp_server.main()
    assert served and "portal" in caplog.text and "copilot" in caplog.text and H1 not in caplog.text
