"""CLI front end. Thin: every rule lives in core."""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pv-memory")
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("vault-check", help="Run the checks the server runs when it opens a store")
    check.add_argument("path", help="Location of the store")
    check.add_argument("--backend", default=None, help="Storage backend (default: PV_MEMORY_BACKEND, else obsidian-git)")
    sub.add_parser("serve", help="Run the MCP server (Phase 1)")
    instr = sub.add_parser("instructions", help="Generate a client's account-level instructions from config and memory")
    instr.add_argument("path", help="Location of the core store")
    instr.add_argument("--client", required=True, help="Client name from the scopes config")
    instr.add_argument("--backend", default=None, help="Storage backend (default: PV_MEMORY_BACKEND, else obsidian-git)")
    instr.add_argument("--connector", default="pv-memory", help="The connector name clients know the server by")
    args = parser.parse_args(argv)
    if args.cmd == "serve":
        from pv_memory.adapters.mcp_server import main as serve

        serve()
        return 0
    if args.cmd == "instructions":
        from pv_memory.core.instructions import for_vault
        from pv_memory.core.preflight import StoreRefused

        try:
            result = for_vault(args.backend, args.path, args.client, args.connector)
        except StoreRefused as e:
            for finding in e.findings:
                print(finding, file=sys.stderr)
            return 1
        print(result.text)
        print(
            f"rev {result.rev} · {len(result.text)}/{result.max_chars} chars · "
            f"{result.pins_included} pins included, {result.pins_dropped} dropped",
            file=sys.stderr,
        )
        return 0 if result.fits else 1
    from pv_memory.core.preflight import check_store

    findings = check_store(args.backend, args.path)
    for finding in findings:
        print(finding)
    errors = sum(f.severity == "error" for f in findings)
    print(f"{len(findings)} findings, {errors} errors", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
