import json
from pathlib import Path

from pv_memory.core.contract import load_contract

EXPECTED = {
    "memory_context", "memory_recall", "memory_get", "memory_remember", "memory_log_episode", "memory_feedback",
    "memory_supersede", "memory_forget", "memory_checkpoint", "memory_why", "memory_review", "memory_verdict",
}
READ_ONLY = {"memory_context", "memory_recall", "memory_get", "memory_why", "memory_review"}


def test_tool_contract__complete_v1__contract_shape():
    tools = {t["name"]: t for t in load_contract("v1")["tools"]}
    assert set(tools) == EXPECTED
    for name, t in tools.items():
        assert t["annotations"]["readOnlyHint"] is (name in READ_ONLY)
        assert t["description"] and t["inputSchema"]["type"] == "object"
    assert tools["memory_forget"]["annotations"]["destructiveHint"] is True


def test_tool_contract__additive_only__required_field_added_fails():
    snapshot = {t["name"]: t for t in json.loads(Path("tests/snapshots/tools.v1.snapshot.json").read_text())["tools"]}
    current = {t["name"]: t for t in load_contract("v1")["tools"]}
    for name, old in snapshot.items():
        assert name in current, f"{name} removed from v1"
        new = current[name]["inputSchema"]
        missing = set(old["inputSchema"]["properties"]) - set(new["properties"])
        assert not missing, f"{name} lost fields {missing}"
        added_required = set(new.get("required", [])) - set(old["inputSchema"].get("required", []))
        assert not added_required, f"{name} made fields required: {added_required}"


def test_tool_contract__server_instructions__instructions_present():
    instructions = load_contract("v1")["instructions"]
    assert "system of record" in instructions and "user_quote" in instructions
