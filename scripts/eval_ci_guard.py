#!/usr/bin/env python3
"""Detect changes that must trigger eval smoke checks."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path


WATCH_PREFIXES = (
    "python-backend/src/pivot/api/routes/eval.py",
    "python-backend/src/pivot/api/routes/knowledge.py",
    "python-backend/src/pivot/application/eval.py",
    "python-backend/src/pivot/application/knowledge.py",
    "python-backend/src/pivot/domain/eval.py",
    "python-backend/src/pivot/domain/knowledge.py",
    "python-backend/src/pivot/infrastructure/providers/",
    "python-backend/src/pivot/infrastructure/repositories/eval.py",
    "python-backend/src/pivot/infrastructure/repositories/knowledge.py",
    "python-backend/src/pivot/workers/eval.py",
    "services/parser-worker/",
    "migrations/",
    "templates/",
)

WATCH_KEYWORDS = (
    "prompt",
    "chunk",
    "model_route",
    "ai_model_route",
    "parser",
)

DEFAULT_PYTHON_BACKEND_URL = "http://127.0.0.1:62601"


def changed_files() -> list[str]:
    env_files = os.getenv("PIVOT_CHANGED_FILES")
    if env_files:
        return [item.strip() for item in env_files.splitlines() if item.strip()]
    base = os.getenv("PIVOT_CI_BASE", "HEAD~1")
    result = subprocess.run(
        ["git", "diff", "--name-only", base, "HEAD"],
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        result = subprocess.run(
            ["git", "diff", "--name-only"],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
        )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def requires_eval(path: str) -> bool:
    lowered = path.lower()
    return lowered.startswith(WATCH_PREFIXES) or any(keyword in lowered for keyword in WATCH_KEYWORDS)


def backend_url() -> str:
    return (
        os.getenv("PIVOT_EVAL_BACKEND_URL")
        or os.getenv("PIVOT_BACKEND_URL")
        or os.getenv("PYTHON_BACKEND_URL")
        or DEFAULT_PYTHON_BACKEND_URL
    ).rstrip("/")


def smoke_command() -> str:
    return os.getenv("PIVOT_EVAL_GUARD_SMOKE_COMMAND", "make eval-system-smoke")


def run_smoke_if_requested(url: str, command: str) -> int:
    if os.getenv("PIVOT_EVAL_GUARD_RUN_SMOKE") not in {"1", "true", "yes"}:
        return 0
    env = os.environ.copy()
    env["PIVOT_BACKEND_URL"] = url
    result = subprocess.run(shlex.split(command), check=False, env=env)
    return result.returncode


def main() -> int:
    files = changed_files()
    matched = [path for path in files if requires_eval(path)]
    marker = Path(os.getenv("PIVOT_EVAL_GUARD_MARKER", ".pivot/eval-required"))
    marker.parent.mkdir(parents=True, exist_ok=True)
    if matched:
        marker.write_text("\n".join(matched) + "\n", encoding="utf-8")
        print("eval_required=true")
        for path in matched:
            print(f"watch {path}")
        url = backend_url()
        command = smoke_command()
        print(f"backend_url={url}")
        print(f"smoke_command=PIVOT_BACKEND_URL={url} {command}")
        return run_smoke_if_requested(url, command)
    else:
        if marker.exists():
            marker.unlink()
        print("eval_required=false")
    return 0


if __name__ == "__main__":
    sys.exit(main())
