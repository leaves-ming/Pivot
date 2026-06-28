#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[1]

TS_TEST_RE = re.compile(r"\b(?:describe|it|test)\s*\(")
PYTEST_RE = re.compile(r"^\s*(?:async\s+def|def)\s+test_", re.MULTILINE)

DEFAULT_THRESHOLDS = {
    "admin_test_files": 25,
    "app_test_files": 15,
    "migrations": 37,
    "python_backend_source_modules": 45,
    "python_backend_api_modules": 12,
    "python_backend_application_modules": 12,
    "python_backend_repository_modules": 12,
    "python_backend_test_files": 25,
    "python_backend_contract_test_files": 6,
}


@dataclass(frozen=True)
class Metric:
    name: str
    value: int
    threshold: int | None
    detail: str

    @property
    def status(self) -> str:
        if self.threshold is None:
            return "info"
        return "ok" if self.value >= self.threshold else "below"

    def to_json(self) -> dict[str, int | str | None]:
        return {
            "name": self.name,
            "value": self.value,
            "threshold": self.threshold,
            "status": self.status,
            "detail": self.detail,
        }


def files_under(root: Path, patterns: tuple[str, ...]) -> list[Path]:
    if not root.exists():
        return []
    files: list[Path] = []
    for pattern in patterns:
        files.extend(path for path in root.rglob(pattern) if path.is_file())
    ignored_parts = {"target", "node_modules", ".next", "__pycache__"}
    return sorted(
        {
            path
            for path in files
            if not any(part in ignored_parts for part in path.relative_to(ROOT).parts)
        }
    )


def count_ts_test_cases(paths: Iterable[Path]) -> int:
    count = 0
    for path in paths:
        count += len(TS_TEST_RE.findall(path.read_text(encoding="utf-8")))
    return count


def count_pytest_cases(paths: Iterable[Path]) -> int:
    count = 0
    for path in paths:
        count += len(PYTEST_RE.findall(path.read_text(encoding="utf-8")))
    return count


def threshold_for(name: str) -> int | None:
    env_name = f"PIVOT_SCALE_THRESHOLD_{name.upper()}"
    if env_name in os.environ:
        return int(os.environ[env_name])
    return DEFAULT_THRESHOLDS.get(name)


def make_metric(name: str, value: int, detail: str) -> Metric:
    return Metric(name=name, value=value, threshold=threshold_for(name), detail=detail)


def collect_metrics() -> list[Metric]:
    admin_test_files = files_under(ROOT / "admin", ("*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx"))
    app_test_files = files_under(ROOT / "apps", ("*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx"))
    migrations = files_under(ROOT / "migrations", ("*.sql",))
    python_backend_source = files_under(ROOT / "python-backend" / "src" / "pivot", ("*.py",))
    python_backend_tests = files_under(ROOT / "python-backend" / "tests", ("test_*.py",))
    python_api_modules = [
        path
        for path in files_under(ROOT / "python-backend" / "src" / "pivot" / "api" / "routes", ("*.py",))
        if path.name != "__init__.py"
    ]
    python_application_modules = [
        path
        for path in files_under(ROOT / "python-backend" / "src" / "pivot" / "application", ("*.py",))
        if path.name != "__init__.py"
    ]
    python_repository_modules = [
        path
        for path in files_under(
            ROOT / "python-backend" / "src" / "pivot" / "infrastructure" / "repositories",
            ("*.py",),
        )
        if path.name != "__init__.py"
    ]
    python_contract_tests = files_under(ROOT / "python-backend" / "tests" / "contracts", ("test_*.py",))

    return [
        make_metric("python_backend_source_modules", len(python_backend_source), "python-backend/src/pivot/**/*.py files"),
        make_metric("python_backend_api_modules", len(python_api_modules), "python-backend API route modules excluding __init__.py"),
        make_metric("python_backend_application_modules", len(python_application_modules), "python-backend application modules excluding __init__.py"),
        make_metric("python_backend_repository_modules", len(python_repository_modules), "python-backend repository modules excluding __init__.py"),
        make_metric("python_backend_test_files", len(python_backend_tests), "python-backend tests/test_*.py files"),
        make_metric("python_backend_test_cases", count_pytest_cases(python_backend_tests), "python-backend pytest test functions"),
        make_metric("python_backend_contract_test_files", len(python_contract_tests), "python-backend contract test files"),
        make_metric("admin_test_files", len(admin_test_files), "admin *.test/spec files"),
        make_metric("admin_test_cases", count_ts_test_cases(admin_test_files), "admin describe/test/it calls"),
        make_metric("app_test_files", len(app_test_files), "apps/* *.test/spec files"),
        make_metric("app_test_cases", count_ts_test_cases(app_test_files), "apps/* describe/test/it calls"),
        make_metric("migrations", len(migrations), "root migrations/*.sql files"),
    ]


def print_table(metrics: list[Metric]) -> None:
    print("Pivot scale and complexity metrics")
    print()
    print(f"{'metric':34} {'value':>7} {'target':>7} {'status':>7}  detail")
    print("-" * 80)
    for metric in metrics:
        target = "-" if metric.threshold is None else str(metric.threshold)
        print(
            f"{metric.name:34} {metric.value:7d} {target:>7} {metric.status:>7}  {metric.detail}"
        )
    print()
    print("Report-only mode: below-threshold metrics do not fail this command.")
    print("Override a threshold with PIVOT_SCALE_THRESHOLD_<METRIC>, for example PIVOT_SCALE_THRESHOLD_ADMIN_TEST_FILES=30.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Report Pivot scale and complexity metrics.")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args()

    metrics = collect_metrics()
    if args.json:
        print(json.dumps([metric.to_json() for metric in metrics], indent=2, sort_keys=True))
    else:
        print_table(metrics)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
