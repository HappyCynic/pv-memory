#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0
"""Stop hook: nudge a memory write when the user said something durable and nothing was recorded.

Reads the hook input on stdin. Blocks the stop once, with a reason Claude sees, only when
(a) the latest user turn looks durable and (b) no memory_remember or memory_log_episode call
happened after it. Exits quietly on any parsing problem.
"""
import json
import re
import sys

DURABLE = re.compile(
    r"\b(remember|from now on|i prefer|i always|i never|my (?:\w+ )?(?:is|are)|we decided|i decided|going forward)\b",
    re.IGNORECASE,
)
WRITE_TOOLS = ("memory_remember", "memory_log_episode", "memory_supersede")


def last_turn_state(path: str) -> tuple[str, bool]:
    user_text, wrote = "", False
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            message = entry.get("message") or {}
            role = message.get("role") or entry.get("type")
            content = message.get("content")
            if role == "user" and isinstance(content, str):
                user_text, wrote = content, False
            elif role == "user" and isinstance(content, list):
                texts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
                if texts:
                    user_text, wrote = " ".join(texts), False
            elif role == "assistant" and isinstance(content, list):
                for c in content:
                    if isinstance(c, dict) and c.get("type") == "tool_use" and any(t in str(c.get("name", "")) for t in WRITE_TOOLS):
                        wrote = True
    return user_text, wrote


def main() -> None:
    try:
        data = json.load(sys.stdin)
        if data.get("stop_hook_active"):
            return
        user_text, wrote = last_turn_state(data["transcript_path"])
    except (OSError, ValueError, KeyError, TypeError):
        return
    if user_text and DURABLE.search(user_text) and not wrote:
        print(json.dumps({
            "decision": "block",
            "reason": "The user's last message looks durable and nothing was recorded in pv-memory. "
                      "If it is a fact, preference or decision they stated, call memory_remember with their exact words; "
                      "otherwise finish without writing.",
        }))


if __name__ == "__main__":
    main()
