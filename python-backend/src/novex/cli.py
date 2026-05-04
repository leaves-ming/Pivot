from __future__ import annotations

import argparse
import asyncio
import re
import sys
from pathlib import Path
from typing import Optional, Sequence

import uvicorn

from pivot.settings import get_settings
from pivot.workers.agent import run_agent_worker_loop, run_agent_worker_once
from pivot.workers.eval import run_eval_worker_loop, run_eval_worker_once

MIGRATION_RE = re.compile(r"^[0-9]{4}_[a-z0-9_]+\.sql$")


def api() -> None:
    settings = get_settings()
    host, port = settings.bind_host_port
    uvicorn.run("pivot.main:app", host=host, port=port, reload=False)


def worker(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog="pivot-worker")
    parser.add_argument("kind", choices=["agent", "eval", "parser"])
    parser.add_argument("--worker-id")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run-once", action="store_true")
    mode.add_argument("--loop", action="store_true")
    parser.add_argument("--tenant-id")
    args = parser.parse_args(list(argv) if argv is not None else None)
    run_mode = "loop" if args.loop else "run_once"
    if args.kind == "parser":
        print(f"pivot-worker kind={args.kind} mode={run_mode} status=skeleton")
        return

    settings = get_settings()
    if args.kind == "agent":
        if args.loop:
            stats = asyncio.run(run_agent_worker_loop(settings, worker_id=args.worker_id))
        else:
            stats = asyncio.run(run_agent_worker_once(settings, worker_id=args.worker_id))
        print(
            "pivot-worker "
            f"kind=agent mode={run_mode} "
            f"claimed={stats.claimed} completed={stats.completed} failed={stats.failed} "
            f"recovered={stats.recovered} skipped={stats.skipped}"
        )
        return

    if args.loop:
        eval_stats = asyncio.run(
            run_eval_worker_loop(
                settings,
                worker_id=args.worker_id,
                tenant_id=args.tenant_id,
            )
        )
    else:
        eval_stats = asyncio.run(
            run_eval_worker_once(
                settings,
                worker_id=args.worker_id,
                tenant_id=args.tenant_id,
            )
        )
    print(
        "pivot-worker "
        f"kind=eval mode={run_mode} "
        f"claimed={eval_stats.claimed} completed={eval_stats.completed} "
        f"failed={eval_stats.failed} skipped={eval_stats.skipped}"
    )


def migrate_check(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog="pivot-migrate-check")
    parser.add_argument(
        "--migrations-dir",
        default=str(Path(__file__).resolve().parents[3] / "migrations"),
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    migrations_dir = Path(args.migrations_dir)
    if not migrations_dir.exists():
        raise SystemExit(f"migrations directory not found: {migrations_dir}")
    bad = [
        path.name
        for path in sorted(migrations_dir.glob("*.sql"))
        if not MIGRATION_RE.match(path.name)
    ]
    if bad:
        raise SystemExit("bad migration filenames: " + ", ".join(bad))
    print("migration filenames ok")


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog="pivot")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("api")
    worker_parser = subcommands.add_parser("worker")
    worker_parser.add_argument("worker_args", nargs=argparse.REMAINDER)
    migrate_parser = subcommands.add_parser("migrate-check")
    migrate_parser.add_argument("migrate_args", nargs=argparse.REMAINDER)
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "api":
        api()
    elif args.command == "worker":
        worker(args.worker_args)
    elif args.command == "migrate-check":
        migrate_check(args.migrate_args)


if __name__ == "__main__":
    main(sys.argv[1:])
