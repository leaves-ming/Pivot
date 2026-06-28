#!/usr/bin/env python3
"""Validate a delivery template package on disk."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def repo_root(start: Path) -> Path:
    cursor = start.resolve()
    while cursor != cursor.parent:
        if (cursor / "package.json").is_file() and (cursor / "templates").is_dir():
            return cursor
        cursor = cursor.parent
    raise RuntimeError("repository root was not found")


def load_manifest(package_dir: Path) -> dict[str, Any]:
    manifest_path = package_dir / "template.json"
    if not manifest_path.is_file():
        raise RuntimeError(f"template.json was not found in {package_dir}")
    with manifest_path.open("r", encoding="utf-8") as manifest_file:
        manifest = json.load(manifest_file)
    if not isinstance(manifest, dict):
        raise RuntimeError("template.json must contain a JSON object")
    return manifest


def require_array(manifest: dict[str, Any], key: str) -> list[Any]:
    value = manifest.get(key)
    if not isinstance(value, list):
        raise RuntimeError(f"{key} must be an array")
    return value


def main() -> int:
    package_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
    package_dir = package_dir.resolve()
    root = repo_root(package_dir)
    manifest = load_manifest(package_dir)

    if manifest.get("schema_version") != "delivery.template.v1":
        raise RuntimeError("schema_version must be delivery.template.v1")

    code = str(manifest.get("code") or "").strip()
    if not code:
        raise RuntimeError("code is required")
    if package_dir.name != code:
        raise RuntimeError(f"package directory must match code: expected {code}")

    roles = require_array(manifest, "roles")
    apps = require_array(manifest, "apps")
    checks = require_array(manifest, "smoke_checks")
    if not roles or not apps or not checks:
        raise RuntimeError("roles, apps, and smoke_checks must not be empty")

    frontend = manifest.get("frontend")
    workspace = frontend.get("workspace") if isinstance(frontend, dict) else None
    if workspace and not (root / str(workspace)).is_dir():
        raise RuntimeError(f"frontend workspace was not found: {workspace}")

    print(
        "PASS template-package-smoke "
        f"code={code} roles={len(roles)} apps={len(apps)} checks={len(checks)}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"FAIL template-package-smoke {error}")
        raise SystemExit(1)
