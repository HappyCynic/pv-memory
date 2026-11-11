from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
jsonschema = pytest.importorskip("jsonschema")

from pv_memory.core.records import nested_keys, schema_supported
from pv_memory.storage.backends.obsidian_git.codec import first_yaml_block, parse_frontmatter

CORE = Path("vault-templates/mem-core")
CONFIG_SCHEMA = __import__("json").loads(Path("schemas/config.schema.json").read_text())


def _validate(defname, data):
    schema = {**CONFIG_SCHEMA, "$ref": f"#/$defs/{defname}"}
    jsonschema.validate(data, schema)


def test_vault__gitignore__plugin_data_excluded():
    assert ".obsidian/plugins/*/data.json" in (CORE / ".gitignore").read_text()


def test_vault__config_validation__templates_validate():
    for name in ("authorities", "policies", "scopes"):
        _validate(name, first_yaml_block((CORE / "_system" / f"{name}.md").read_text()))


def test_vault__schema_stamp__template_supported():
    fm, _ = parse_frontmatter((CORE / "_system/policies.md").read_text())
    _validate("policies_frontmatter", fm)
    assert schema_supported(fm["pv_memory_schema"])
    assert not schema_supported(2)


def test_vault__flat_frontmatter__nested_object_flagged():
    assert nested_keys({"id": "clm-X", "extra": {"a": 1}}, "semantic") == ["extra"]
    assert nested_keys({"name": "x", "metadata": {"a": 1}}, "procedural") == []
