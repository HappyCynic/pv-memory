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


def _openspec_pin() -> str:
    match = re.search(r"@fission-ai/openspec@(\d+\.\d+\.\d+)", (ROOT / "CLAUDE.md").read_text())
    assert match, "CLAUDE.md must pin the OpenSpec version"
    return match.group(1)


def test_openspec_version_is_the_same_everywhere() -> None:
    pin = _openspec_pin()
    workflows = ROOT / ".github" / "workflows"
    assert f"@fission-ai/openspec@{pin}" in (workflows / "ci.yml").read_text()
    assert f"openspec_version: {pin}" in (workflows / "agent.yml").read_text()
    generated = sorted((ROOT / ".claude").glob("skills/openspec-*/SKILL.md"))
    generated += sorted((ROOT / ".claude" / "commands" / "opsx").glob("*.md"))
    assert generated, "openspec init output is missing"
    for path in generated:
        versions = set(re.findall(r'generatedBy: "([^"]+)"', path.read_text()))
        assert versions <= {pin}, (path, versions)


def test_claude_md_describes_the_issue_workflow() -> None:
    text = (ROOT / "CLAUDE.md").read_text()
    for phrase in ("agent:propose", "agent:implement", "**draft**", "**Never** merge, approve", "## Before finishing"):
        assert phrase in text, phrase
    assert "Every code change includes tests" in text and "CHANGELOG.md" in text


def test_agent_workflows_are_pinned_and_use_only_the_agent_environment() -> None:
    """The issue pipeline and weekly maintenance (HappyCynic/.github actions) run from pinned
    commits, on this project's toolchain, with the Claude token only from the `agent` environment."""
    workflows = ROOT / ".github" / "workflows"
    for name, action in (("agent.yml", "agent-sdlc"), ("maintenance.yml", "agent-maintenance")):
        text = (workflows / name).read_text()
        assert re.search(rf"uses: HappyCynic/\.github/actions/{action}@[0-9a-f]{{40}} ", text), name
        assert "environment: agent" in text and "permissions: {}" in text, name
        assert "uv python install 3.14 && uv sync --frozen --all-groups" in text, name
        assert "secrets.CLAUDE_CODE_OAUTH_TOKEN" in text and text.count("secrets.") == 1, name
    triggers = re.findall(r"github\.event\.label\.name == '([a-z:]+)'", (workflows / "agent.yml").read_text())
    assert set(triggers) == {"agent:propose", "agent:implement"}


def test_image_is_published_only_after_the_checks_pass() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    # The image check builds and smoke-tests beside the tests and never pushes; only the publish job pushes,
    # on main and tags, after every check (the image check included) has passed.
    check = text[text.index("\n  image:") : text.index("\n  publish:")]
    assert "file: deploy/Dockerfile" in check and "push:" not in check and "login-action" not in check
    publish = text[text.index("\n  publish:") : text.index("\n  release:")]
    assert "if: github.event_name == 'push'" in publish
    assert "needs: [python, openspec, image]" in publish and "file: deploy/Dockerfile" in publish
    assert "needs: publish" in text[text.index("\n  release:") :]
    # A release published from GitHub's release form already exists when its tag push gets
    # here: the job adds the image notes to it, once, instead of failing to create it again.
    release = text[text.index("\n  release:") :]
    view = release.index('gh release view "$GITHUB_REF_NAME"')
    assert view < release.index("gh release edit") and view < release.index("gh release create")
    assert "^## Container image" in release
