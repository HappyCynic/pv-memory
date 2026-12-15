#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0
"""SessionStart hook: ask Claude to load pv-memory context before working.

Prints hookSpecificOutput.additionalContext, which Claude Code adds to the session.
"""
import json

CONTEXT = (
    "pv-memory is connected. Before work that touches the user's projects, people or preferences, "
    "call memory_context (client: claude-code) and keep the handle. Follow the pv-memory-protocol skill."
)

print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": CONTEXT}}))
