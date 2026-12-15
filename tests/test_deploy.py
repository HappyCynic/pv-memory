# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The example compose files agree with each other and with the setup guide."""
import re
from pathlib import Path

import yaml

DEPLOY = Path(__file__).parent.parent / "deploy"
GUIDE = Path(__file__).parent.parent / "docs" / "setup-obsidian.md"


def _compose(name: str) -> dict:
    return yaml.safe_load((DEPLOY / name).read_text())


def test_deploy__example_compose__files_mode_needs_no_secrets():
    base = _compose("docker-compose.yml")
    assert "secrets" not in base
    assert all("secrets" not in service for service in base["services"].values())
    assert "secrets" not in base["x-image"]
    assert base["services"]["pv-memory-scheduler"]["command"][:2] == ["pv-memory", "schedule"]


def test_deploy__example_compose__stores_writable_by_the_scheduler_only():
    base = _compose("docker-compose.yml")
    server = base["services"]["pv-memory"]["volumes"]
    (stores,) = [v for v in server if isinstance(v, dict) and v.get("target") == "/data/stores"]
    assert stores["read_only"] is True and stores["volume"]["subpath"] == "stores"
    assert base["services"]["pv-memory-scheduler"]["volumes"] == ["pv-memory-data:/data"]  # read-write


def test_deploy__example_compose__only_the_scheduler_gets_secrets():
    for name in ("docker-compose.git.yml", "docker-compose.encrypted.yml"):
        overlay = _compose(name)
        assert set(overlay["services"]) == {"pv-memory-scheduler"}, name


def test_deploy__example_compose__overlays_declare_their_secrets():
    git, encrypted = _compose("docker-compose.git.yml"), _compose("docker-compose.encrypted.yml")
    declared = set(git["secrets"]) | set(encrypted["secrets"])
    for overlay in (git, encrypted):
        assert set(overlay["services"]["pv-memory-scheduler"]["secrets"]) <= declared
        for secret in overlay["secrets"].values():
            assert secret["file"].startswith("./secrets/")
    env = encrypted["services"]["pv-memory-scheduler"]["environment"]
    assert env["PV_MEMORY_OBSIDIAN_SYNC"] == "encrypted"
    assert env["PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE"] == "/run/secrets/encryption_password"
    assert "encryption_password" in encrypted["services"]["pv-memory-scheduler"]["secrets"]


def test_deploy__example_compose__guide_names_mounted_secrets():
    git = _compose("docker-compose.git.yml")
    named = set(re.findall(r"/run/secrets/(\w+)", GUIDE.read_text()))
    assert named, "the setup guide names no secrets"
    assert named <= set(git["secrets"]) | {"encryption_password"}


def test_deploy__container_image__runs_as_a_user_it_creates():
    dockerfile = (DEPLOY / "Dockerfile").read_text()
    (uid,) = re.findall(r"^USER (\d+)\s*$", dockerfile, re.MULTILINE)
    assert re.search(rf"useradd [^\n]*--uid {uid}\b", dockerfile), "ssh needs a passwd entry for the runtime uid"


def test_deploy__example_compose__server_reads_the_token_config():
    server = _compose("docker-compose.yml")["services"]["pv-memory"]
    assert "../config/pv-memory.yaml:/app/config/pv-memory.yaml:ro" in server["volumes"]
    assert "/healthz" in " ".join(server["healthcheck"]["test"])
    assert "volumes" not in _compose("docker-compose.git.yml")["services"]["pv-memory-scheduler"]
