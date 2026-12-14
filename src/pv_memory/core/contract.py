# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Access to the frozen tool contract (schemas/tools.v1.json)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def schemas_dir() -> Path:
    env = os.environ.get("PV_MEMORY_SCHEMAS")
    return Path(env) if env else Path(__file__).resolve().parents[3] / "schemas"


def load_contract(version: str = "v1") -> dict[str, Any]:
    return json.loads((schemas_dir() / f"tools.{version}.json").read_text(encoding="utf-8"))
