#!/usr/bin/env python3
"""Run the M5 eval dataset through the local Pivot backend."""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List


BACKEND_URL = (
    os.getenv("PIVOT_EVAL_BACKEND_URL")
    or os.getenv("PIVOT_BACKEND_URL")
    or "http://127.0.0.1:8080"
).rstrip("/")
TENANT_ID = os.getenv("PIVOT_EVAL_TENANT_ID", "00000000-0000-0000-0000-000000000101")
USER_ID = os.getenv("PIVOT_EVAL_USER_ID", "00000000-0000-0000-0000-000000009001")
ROLE_CODES = os.getenv("PIVOT_EVAL_ROLE_CODES", "customer_admin")
DATASET_CODE = os.getenv("PIVOT_EVAL_DATASET_CODE", "training_smoke")
MIN_CASES = int(os.getenv("PIVOT_EVAL_MIN_CASES", "20"))
TIMEOUT_SECONDS = float(os.getenv("PIVOT_EVAL_TIMEOUT_SECONDS", "120"))
REPORT_PATH = os.getenv("PIVOT_EVAL_REPORT_PATH")


def request(path: str, method: str = "GET", body: Dict[str, Any] | None = None) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{BACKEND_URL}{path}",
        data=data,
        method=method,
        headers={
            "content-type": "application/json",
            "x-pivot-tenant-id": TENANT_ID,
            "x-pivot-user-id": USER_ID,
            "x-pivot-role-codes": ROLE_CODES,
        },
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload["data"]


def dataset_id() -> str:
    datasets: List[Dict[str, Any]] = request("/api/admin/evals/datasets")
    for dataset in datasets:
        if dataset.get("code") == DATASET_CODE:
            if int(dataset.get("case_count") or 0) < MIN_CASES:
                raise RuntimeError(
                    f"eval dataset {DATASET_CODE} has {dataset.get('case_count')} cases, expected at least {MIN_CASES}"
                )
            return str(dataset["id"])
    raise RuntimeError(f"eval dataset not found: {DATASET_CODE}")


def main() -> int:
    started = time.monotonic()
    try:
        eval_dataset_id = dataset_id()
        detail = request(
            "/api/admin/evals/runs",
            method="POST",
            body={
                "eval_dataset_id": eval_dataset_id,
                "config": {"source": "scripts/eval_system_smoke.py"},
            },
        )
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, json.JSONDecodeError, RuntimeError) as error:
        print(f"FAIL eval-system-smoke {error}")
        return 1

    run = detail["run"]
    results = detail["results"]
    passed = int(run.get("passed_count") or 0)
    failed = int(run.get("failed_count") or 0)
    total = len(results)
    elapsed_ms = int((time.monotonic() - started) * 1000)

    for result in results:
        status = "PASS" if result.get("status") == "passed" else "FAIL"
        score = float((result.get("metrics") or {}).get("score") or 0)
        error = result.get("error_message") or ""
        suffix = f" - {error}" if error else ""
        print(f"{status} {result.get('case_type')} score={score:.2f}{suffix}")

    report = {
        "backend_url": BACKEND_URL,
        "tenant_id": TENANT_ID,
        "dataset_code": DATASET_CODE,
        "run_id": run.get("id"),
        "status": run.get("status"),
        "passed": passed,
        "failed": failed,
        "total": total,
        "elapsed_ms": elapsed_ms,
        "summary": run.get("summary"),
        "results": results,
    }
    if REPORT_PATH:
        with open(REPORT_PATH, "w", encoding="utf-8") as report_file:
            json.dump(report, report_file, indent=2, sort_keys=True)
            report_file.write("\n")

    print(
        f"SUMMARY status={run.get('status')} passed={passed} failed={failed} "
        f"total={total} elapsed_ms={elapsed_ms}"
    )
    return 0 if total >= MIN_CASES and failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
