"""CLI front end. Thin: every rule lives in core."""
from __future__ import annotations

import argparse
import os
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pv-memory")
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("vault-check", help="Validate a vault against schemas/ (Phase 0)")
    check.add_argument("path")
    sub.add_parser("serve", help="Run the MCP server (Phase 1)")
    instr = sub.add_parser("instructions", help="Generate a client's account-level instructions from config and memory")
    instr.add_argument("path", help="Location of the core store")
    instr.add_argument("--client", required=True, help="Client name from the scopes config")
    instr.add_argument("--backend", default=os.environ.get("PV_MEMORY_BACKEND", "obsidian-git"))
    instr.add_argument("--connector", default="pv-memory", help="The connector name clients know the server by")
    args = parser.parse_args(argv)
    if args.cmd == "serve":
        from pv_memory.adapters.mcp_server import main as serve

        serve()
        return 0
    if args.cmd == "instructions":
        from pv_memory.core.instructions import for_vault

        result = for_vault(args.backend, args.path, args.client, args.connector)
        print(result.text)
        print(
            f"rev {result.rev} · {len(result.text)}/{result.max_chars} chars · "
            f"{result.pins_included} pins included, {result.pins_dropped} dropped",
            file=sys.stderr,
        )
        return 0 if result.fits else 1
    print("vault-check is a Phase 0 task: see openspec/changes/add-vault-foundation/tasks.md", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
