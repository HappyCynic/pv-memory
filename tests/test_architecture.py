"""Thin front ends: adapters and jobs never parse vault files or build records (adapted from kanbanr)."""
import ast
from pathlib import Path

FRONT_ENDS = [Path("src/pv_memory/adapters"), Path("src/pv_memory/jobs")]
FORBIDDEN_IMPORTS = {"yaml", "frontmatter"}
FORBIDDEN_CALLS = {"open", "read_text", "write_text", "read_bytes", "write_bytes"}


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [f"import {a.name}" for a in node.names if a.name.split(".")[0] in FORBIDDEN_IMPORTS]
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in FORBIDDEN_IMPORTS:
            found.append(f"from {node.module} import")
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
            if name in FORBIDDEN_CALLS:
                found.append(f"call {name}()")
    return found


def test_core_architecture__thin_front_ends__adapter_yaml_import_fails():
    problems = {str(p): v for d in FRONT_ENDS for p in d.rglob("*.py") if (v := _violations(p))}
    assert problems == {}, f"front ends must call core instead: {problems}"


def test_core_architecture__thin_front_ends__detector_catches_violation(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("import yaml\nopen('x')\n")
    assert _violations(bad) == ["import yaml", "call open()"]


def _backend_imports(path: Path) -> list[str]:
    """Imports that would tie core to one backend or embedder runtime: a backend package, an embedder module or a
    native-format parser."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    mods += [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    return [m for m in mods if m.startswith(("pv_memory.storage.backends.", "pv_memory.storage.embedders."))
            or m.split(".")[0] in FORBIDDEN_IMPORTS]


def test_storage_port__backend_neutral_core__detector_catches_yaml(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("import yaml\nfrom pv_memory.storage.backends.obsidian import codec\n"
                   "from pv_memory.storage.embedders.fastembed import FastembedEmbedder\n")
    assert _backend_imports(bad) == ["yaml", "pv_memory.storage.backends.obsidian", "pv_memory.storage.embedders.fastembed"]


def test_storage_port__backend_neutral_core__core_imports_no_backend_package():
    problems = {str(p): v for p in Path("src/pv_memory/core").rglob("*.py") if (v := _backend_imports(p))}
    assert problems == {}, f"core must reach storage through the port and open_store: {problems}"
