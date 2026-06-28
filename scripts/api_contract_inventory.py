#!/usr/bin/env python3
"""Print a local API contract inventory from Python routes and frontend usage."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
PYTHON_ROUTE_DIR = ROOT / "python-backend" / "src" / "pivot" / "api" / "routes"
FRONTEND_DIRS = [ROOT / "admin", ROOT / "apps"]
METHOD_NAMES = ("get", "post", "patch", "put", "delete")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print JSON instead of text.")
    args = parser.parse_args()

    inventory = {
        "python_routes": python_routes(),
        "frontend_routes": frontend_routes(),
    }
    if args.json:
        print(json.dumps(inventory, indent=2, sort_keys=True))
    else:
        print_text(inventory)
    return 0


def python_routes() -> list[dict[str, Any]]:
    routes: list[dict[str, Any]] = []
    for source in sorted(PYTHON_ROUTE_DIR.glob("*.py")):
        text = source.read_text(encoding="utf-8")
        for method, path in iter_fastapi_routes(text):
            routes.append(
                {
                    "source": str(source.relative_to(ROOT)),
                    "path": path,
                    "methods": [method],
                }
            )
    return sorted(routes, key=lambda item: (item["path"], item["source"]))


def frontend_routes() -> list[dict[str, Any]]:
    routes: dict[tuple[str, str], dict[str, Any]] = {}
    for source in frontend_sources():
        text = source.read_text(encoding="utf-8")
        for raw_path in re.findall(r'["`]([^"`]*?/api/[^"`]*)["`]', text):
            path = normalize_frontend_path(raw_path)
            if not path.startswith("/api/"):
                continue
            key = (path, str(source.relative_to(ROOT)))
            routes[key] = {
                "source": str(source.relative_to(ROOT)),
                "path": path,
            }
    return sorted(routes.values(), key=lambda item: (item["path"], item["source"]))


def frontend_sources() -> Iterable[Path]:
    for directory in FRONTEND_DIRS:
        if not directory.exists():
            continue
        for pattern in ("*.ts", "*.tsx"):
            yield from directory.rglob(pattern)


def iter_fastapi_routes(text: str) -> Iterable[tuple[str, str]]:
    pattern = re.compile(
        rf"@router\.({'|'.join(METHOD_NAMES)})\(\s*[\"']([^\"']+)[\"']",
        flags=re.MULTILINE,
    )
    for match in pattern.finditer(text):
        yield match.group(1).upper(), match.group(2)


def normalize_frontend_path(path: str) -> str:
    normalized = path[path.find("/api/") :]
    normalized = re.sub(r"\$\{([^}]+)\}", lambda match: "{" + match.group(1) + "}", normalized)
    normalized = re.sub(r"\?.*$", "", normalized)
    return normalized


def print_text(inventory: dict[str, Any]) -> None:
    print("Python routes:")
    for route in inventory["python_routes"]:
        print(f"  {','.join(route['methods']):10s} {route['path']}  # {route['source']}")
    print()
    print("Frontend route references:")
    for route in inventory["frontend_routes"]:
        print(f"  {route['path']}  # {route['source']}")


if __name__ == "__main__":
    raise SystemExit(main())
