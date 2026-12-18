# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""CLI front end. Thin: every rule lives in core."""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pv-memory")
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("vault-check", help="Run the checks the server runs when it opens a store")
    check.add_argument("path", help="Location of the store")
    check.add_argument("--backend", default=None, help="Storage backend (default: PV_MEMORY_BACKEND, else obsidian)")
    watch = sub.add_parser("watch", help="Fetch each store every 2 minutes and log commit-to-fetch lag")
    watch.add_argument("paths", nargs="+", help="Locations of the server's store clones")
    watch.add_argument("--backend", default=None, help="Storage backend (default: PV_MEMORY_BACKEND, else obsidian)")
    watch.add_argument("--once", action="store_true", help="Run one pass and exit")
    schedule = sub.add_parser("schedule", help="Run the scheduler: the flusher every 15 seconds and the watcher "
                              "every 2 minutes; the first path is the core store (Phase 2)")
    schedule.add_argument("paths", nargs="+", help="Locations of the server's store clones, core store first")
    schedule.add_argument("--backend", default=None, help="Storage backend (default: PV_MEMORY_BACKEND, else obsidian)")
    schedule.add_argument("--once", action="store_true", help="Run one pass and exit")
    sub.add_parser("serve", help="Run the MCP server (Phase 1)")
    sub.add_parser("journal-rebuild", help="Reload the access journal (PV_MEMORY_DATA_DIR) from the system store's "
                   "copies; events and notes not copied yet are kept")
    sub.add_parser("hash-token", help="Print a new bearer token and its SHA-256 for config/pv-memory.yaml; reads no "
                   "config and starts nothing")
    instr = sub.add_parser("instructions", help="Generate a client's account-level instructions from config and memory")
    instr.add_argument("path", help="Location of the core store")
    instr.add_argument("--client", required=True, help="Client name from the scopes config")
    instr.add_argument("--backend", default=None, help="Storage backend (default: PV_MEMORY_BACKEND, else obsidian)")
    instr.add_argument("--connector", default="pv-memory", help="The connector name clients know the server by")
    probes = sub.add_parser("probes", help="Run the eval probe set through recall and score each family")
    probes.add_argument("probes", help="A probes.yaml file, or a system store holding evals/probes.yaml")
    probes.add_argument("--core", required=True, help="Location of the core store (its configs, or with --live its records)")
    probes.add_argument("--live", action="store_true", help="Recall over the core store's records instead of the seeds")
    probes.add_argument("--backend", default=None, help="Storage backend (default: PV_MEMORY_BACKEND, else obsidian)")
    probes.add_argument("--embedder", default=None, help="Embedder (default: PV_MEMORY_EMBEDDER, else none)")
    probes.add_argument("--model", default=None, help="Embedding model (default: PV_MEMORY_EMBED_MODEL, else the "
                                                      "embedder's default)")
    args = parser.parse_args(argv)
    if args.cmd == "probes":
        from pv_memory.core.probes import run_paths

        report = run_paths(args.probes, args.core, args.backend, args.live, args.embedder, args.model)
        print(report.to_text())
        return 0 if all(o.correct for o in report.outcomes) else 1
    if args.cmd == "journal-rebuild":
        from pv_memory.core.flush import rebuild_deployment_journal

        rebuilt = rebuild_deployment_journal()
        print(f"restored {rebuilt.events} events and {rebuilt.notes} notes" if rebuilt else "nothing to restore")
        return 0
    if args.cmd == "serve":
        from pv_memory.adapters.mcp_server import main as serve

        serve()
        return 0
    if args.cmd == "watch":
        import logging

        from pv_memory.jobs import watcher

        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
        if args.once:
            watcher.run_once(args.backend, args.paths)
        else:
            try:
                watcher.watch(args.backend, args.paths)
            except KeyboardInterrupt:
                print("stopped")
        return 0
    if args.cmd == "hash-token":
        from pv_memory.core.access import new_token

        token, digest = new_token()
        print(f"token: {token}")
        print(f"sha256: {digest}")
        return 0
    if args.cmd == "schedule":
        import logging

        from pv_memory.jobs import scheduler

        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
        try:
            scheduler.run(args.backend, args.paths, once=args.once)
        except KeyboardInterrupt:
            print("stopped")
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
            f"{result.pins_included} pins included, {result.pins_dropped} dropped"
            + (f", {result.pins_lapsed} edited since approval" if result.pins_lapsed else ""),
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
