#!/usr/bin/env python3
"""Check M7 production readiness against a running Pivot backend."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any, Dict


BACKEND_URL = (
    os.getenv("PIVOT_PRODUCTION_BACKEND_URL")
    or os.getenv("PIVOT_BACKEND_URL")
    or "http://127.0.0.1:8080"
).rstrip("/")
TENANT_ID = os.getenv("PIVOT_PRODUCTION_TENANT_ID", "00000000-0000-0000-0000-000000000101")
USER_ID = os.getenv("PIVOT_PRODUCTION_USER_ID", "00000000-0000-0000-0000-000000009001")
ROLE_CODES = os.getenv("PIVOT_PRODUCTION_ROLE_CODES", "customer_admin")
ALLOW_WARNINGS = os.getenv("PIVOT_PRODUCTION_ALLOW_WARNINGS", "true").lower() in {"1", "true", "yes"}


def request(path: str) -> Dict[str, Any]:
    req = urllib.request.Request(
        f"{BACKEND_URL}{path}",
        headers={
            "x-pivot-tenant-id": TENANT_ID,
            "x-pivot-user-id": USER_ID,
            "x-pivot-role-codes": ROLE_CODES,
        },
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload["data"]


def main() -> int:
    try:
        report = request("/api/admin/production/readiness")
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, json.JSONDecodeError) as error:
        print(f"FAIL production-readiness {error}")
        return 1

    failed_critical = []
    failed_warning = []
    for check in report.get("checks") or []:
        status = "PASS" if check.get("status") == "passed" else "FAIL"
        print(f"{status} {check.get('name')} severity={check.get('severity')} - {check.get('detail')}")
        if check.get("status") != "passed" and check.get("severity") == "critical":
            failed_critical.append(check)
        elif check.get("status") != "passed":
            failed_warning.append(check)

    print(
        f"SUMMARY status={report.get('status')} critical_failed={len(failed_critical)} "
        f"warnings_failed={len(failed_warning)}"
    )
    print(
        "SUMMARY policies="
        f"{len(report.get('security_policies') or [])} observability="
        f"{len(report.get('observability_rules') or [])} soak_runs="
        f"{len(report.get('soak_runs') or [])} circuit_breakers="
        f"{len(report.get('model_circuit_breakers') or [])} model_alerts="
        f"{len(report.get('model_ops_alerts') or [])} alert_deliveries="
        f"{len(report.get('alert_deliveries') or [])} rollouts="
        f"{len(report.get('rollout_policies') or [])}"
    )
    if failed_critical:
        return 1
    if failed_warning and not ALLOW_WARNINGS:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
