# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Storage: reading the server config file (config/pv-memory.yaml). It is YAML, so it is parsed here, not in core;
core validates what comes back (core/access.py)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class Unreadable(ValueError):
    """The file exists but is not YAML this module can read. The message names the error type only."""


def read(path: str | Path) -> Any:
    """The file's parsed contents. Raises FileNotFoundError when it is missing, Unreadable when it does not parse."""
    try:
        return yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise
    except (OSError, yaml.YAMLError) as e:
        raise Unreadable(type(e).__name__) from e
