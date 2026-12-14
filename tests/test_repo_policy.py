# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Checks the repository against its publishing rules: licence, community files, SPDX headers,
pinned CI actions, and nothing deployment-specific committed (CLAUDE.md invariants)."""
from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPDX = "SPDX-License-Identifier: Apache-2.0"


def _tracked_files() -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return [ROOT / f for f in out.splitlines() if (ROOT / f).is_file()]


def test_licence_and_community_files_are_present() -> None:
    assert "Apache License" in (ROOT / "LICENSE").read_text()[:200]
    assert "Happy Cynic Software LLC" in (ROOT / "NOTICE").read_text()
    for name in ("SECURITY.md", "CODE_OF_CONDUCT.md", "CONTRIBUTING.md", "CHANGELOG.md"):
        assert (ROOT / name).is_file(), name
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["license"] == "Apache-2.0"
    assert set(project["license-files"]) >= {"LICENSE", "NOTICE"}


def test_image_build_gets_the_files_the_package_needs() -> None:
    # pyproject names README, LICENSE and NOTICE, so the build fails if the image lacks them.
    dockerfile = (ROOT / "deploy" / "Dockerfile").read_text()
    allowed = (ROOT / ".dockerignore").read_text().splitlines()
    for name in ("README.md", "LICENSE", "NOTICE"):
        assert name in dockerfile and f"!{name}" in allowed, name


def test_spdx_header_on_python_files() -> None:
    for path in _tracked_files():
        if path.suffix != ".py" or not path.read_text().strip():
            continue
        assert SPDX in path.read_text()[:300], path


def test_workflow_actions_are_pinned_to_commits() -> None:
    for path in (ROOT / ".github" / "workflows").glob("*.yml"):
        assert SPDX in path.read_text()[:300], path
        for ref in re.findall(r"uses:\s*([^\s#]+)", path.read_text()):
            if ref.startswith("./"):
                continue
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), f"{path.name}: {ref}"


def test_nothing_deployment_specific_is_committed() -> None:
    private_ip = re.compile(r"\b(10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)\b")
    for path in _tracked_files():
        if path.suffix in (".png", ".jpg", ".lock"):
            continue
        text = path.read_text(errors="ignore")
        assert not private_ip.search(text), f"{path}: private IP address"
        # A deployment's host names; the project's own email addresses are fine.
        assert not re.search(r"[a-z0-9-]+\.happycynic\.com", text), f"{path}: host name"
