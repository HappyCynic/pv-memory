#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0
"""SessionStart hook: ask Claude to load pv-memory context before working.

Prints hookSpecificOutput.additionalContext, which Claude Code adds to the session. The client name is the one this
Claude Code client uses with pv-memory: PV_MEMORY_CLIENT, or claude-code when it is unset. The bearer token sent with
each call must allow that name.
"""
import json
import os

client = os.environ.get("PV_MEMORY_CLIENT", "").strip() or "claude-code"
CONTEXT = (
    "pv-memory is connected. Before work that touches the user's projects, people or preferences, "
    f"call memory_context (client: {client}) and keep the handle. Follow the pv-memory-protocol skill."
)

print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": CONTEXT}}))
