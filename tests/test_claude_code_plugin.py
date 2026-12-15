# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The Claude Code plugin's hooks, run as Claude Code runs them: a subprocess fed JSON on stdin."""
import json
import os
import subprocess
import sys
from pathlib import Path

PLUGIN = Path("plugin/pv-memory-claude-code")


def _run(script: str, stdin: str = "", **env: str) -> subprocess.CompletedProcess[str]:
    environ = {k: v for k, v in os.environ.items() if k != "PV_MEMORY_CLIENT"} | env
    return subprocess.run([sys.executable, str(PLUGIN / "scripts" / script)], input=stdin, capture_output=True,
                          text=True, env=environ, timeout=10, check=False)


def _context(**env: str) -> str:
    done = _run("session_start.py", **env)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "SessionStart"
    return out["additionalContext"]


def test_claude_code_plugin__session_start_context__default_client_name():
    text = _context()
    assert "memory_context (client: claude-code)" in text and "pv-memory-protocol" in text
    assert "http" not in text and "Bearer" not in text  # names no server or token


def test_claude_code_plugin__session_start_context__client_name_from_the_environment():
    assert "memory_context (client: claude-code-work)" in _context(PV_MEMORY_CLIENT="claude-code-work")


def _transcript(tmp_path: Path, *entries: dict) -> Path:
    path = tmp_path / "transcript.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")
    return path


def _user(text: str) -> dict:
    return {"type": "user", "message": {"role": "user", "content": text}}


def _assistant_tool(name: str) -> dict:
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "name": name, "input": {}}]}}


def _stop(transcript: Path, active: bool = False) -> subprocess.CompletedProcess[str]:
    return _run("stop_nudge.py", json.dumps({"transcript_path": str(transcript), "stop_hook_active": active}))


def test_claude_code_plugin__stop_nudge__durable_and_unrecorded(tmp_path):
    done = _stop(_transcript(tmp_path, _user("From now on I prefer tea")))
    assert done.returncode == 0
    out = json.loads(done.stdout)
    assert out["decision"] == "block" and "memory_remember" in out["reason"]


def test_claude_code_plugin__stop_nudge__already_recorded(tmp_path):
    transcript = _transcript(tmp_path, _user("From now on I prefer tea"),
                             _assistant_tool("mcp__pv-memory__memory_remember"))
    done = _stop(transcript)
    assert done.returncode == 0 and done.stdout == ""


def test_claude_code_plugin__stop_nudge__never_loops(tmp_path):
    done = _stop(_transcript(tmp_path, _user("From now on I prefer tea")), active=True)
    assert done.returncode == 0 and done.stdout == ""


def test_claude_code_plugin__stop_nudge__unreadable_input_ignored(tmp_path):
    for stdin in ("not json", json.dumps({"transcript_path": str(tmp_path / "missing.jsonl")})):
        done = _run("stop_nudge.py", stdin)
        assert done.returncode == 0 and done.stdout == "", stdin


def test_claude_code_plugin__installable_plugin__manifest_and_hooks_valid():
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    marketplace = json.loads(Path(".claude-plugin/marketplace.json").read_text())
    assert {"name", "owner", "plugins"} <= set(marketplace) and marketplace["owner"]["name"]
    (entry,) = [p for p in marketplace["plugins"] if p["name"] == manifest["name"]]
    assert entry["source"].startswith("./") and ".." not in entry["source"]
    assert Path(entry["source"]).resolve() == PLUGIN.resolve()
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
    commands = [h["command"] for groups in hooks.values() for group in groups for h in group["hooks"]]
    assert set(hooks) == {"SessionStart", "Stop"} and commands
    for command in commands:
        script = command.split("${CLAUDE_PLUGIN_ROOT}/", 1)[1].split('"', 1)[0]
        assert (PLUGIN / script).is_file(), command


def test_claude_code_plugin__installable_plugin__skill_copy_matches():
    bundled = PLUGIN / "skills" / "pv-memory-protocol" / "SKILL.md"
    assert bundled.read_bytes() == Path("skills/pv-memory-protocol/SKILL.md").read_bytes()
