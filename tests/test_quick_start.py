# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The deployment quick start stays in step with the settings the code reads (add-onboarding)."""
import re
from pathlib import Path

QUICK_START = Path("docs/quick-start.md")
SETTING = re.compile(r"PV_MEMORY_[A-Z_]+")
READERS = [*Path("src").rglob("*.py"), Path("deploy/Dockerfile"), *Path("deploy").glob("docker-compose*.yml")]


def _read_settings() -> set[str]:
    return {s for path in READERS for s in SETTING.findall(path.read_text(encoding="utf-8"))}


def test_onboarding__deployment_quick_start__settings_documented():
    read = _read_settings()
    for name, path in (("quick start", QUICK_START), (".env.example", Path(".env.example"))):
        documented = set(SETTING.findall(path.read_text(encoding="utf-8")))
        assert read - documented == set(), f"{name} misses {sorted(read - documented)}"
        assert documented - read == set(), f"{name} documents settings nothing reads: {sorted(documented - read)}"


def test_onboarding__deployment_quick_start__quick_start_hands_off_to_onboarding():
    text = QUICK_START.read_text(encoding="utf-8")
    steps = re.findall(r"^## (\d+)\. (.*)$", text, flags=re.MULTILINE)
    last = text.split(f"## {steps[-1][0]}. ")[-1]
    assert "`onboarding`" in last and "configuration continues there" in last
    assert not re.search(r"^\|\s*(Client|claude)\b.*\|.*(general|personal|family)", text, flags=re.MULTILINE | re.IGNORECASE)
