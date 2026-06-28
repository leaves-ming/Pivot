#!/usr/bin/env python3
"""Run a delivery template smoke check against the local Pivot backend."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any, Dict, List


BACKEND_URL = (
    os.getenv("PIVOT_DELIVERY_BACKEND_URL")
    or os.getenv("PIVOT_BACKEND_URL")
    or "http://127.0.0.1:8080"
).rstrip("/")
TENANT_ID = os.getenv("PIVOT_DELIVERY_TENANT_ID", "00000000-0000-0000-0000-000000000101")
USER_ID = os.getenv("PIVOT_DELIVERY_USER_ID", "00000000-0000-0000-0000-000000009001")
ROLE_CODES = os.getenv("PIVOT_DELIVERY_ROLE_CODES", "customer_admin")
TEMPLATE_CODE = os.getenv("PIVOT_DELIVERY_TEMPLATE_CODE", "training-app")
TIMEOUT_SECONDS = float(os.getenv("PIVOT_DELIVERY_TIMEOUT_SECONDS", "60"))
DRY_RUN = os.getenv("PIVOT_DELIVERY_DRY_RUN", "1").strip().lower() not in {"0", "false", "no"}
IMPORT_SOURCE_PATH = os.getenv("PIVOT_DELIVERY_IMPORT_SOURCE_PATH")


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


def template_id() -> str:
    templates: List[Dict[str, Any]] = request("/api/admin/delivery/templates")
    for template in templates:
        if template.get("code") == TEMPLATE_CODE:
            return str(template["id"])
    raise RuntimeError(f"delivery template not found: {TEMPLATE_CODE}")


def main() -> int:
    try:
        if IMPORT_SOURCE_PATH:
            request(
                "/api/admin/delivery/templates",
                method="POST",
                body={"source_path": IMPORT_SOURCE_PATH},
            )
        selected_template_id = template_id()
        action = "dry-run" if DRY_RUN else "apply"
        response = request(
            f"/api/admin/delivery/templates/{selected_template_id}/{action}",
            method="POST",
            body={"overrides": {}, "dry_run": DRY_RUN},
        )
        smoke = response.get("smoke")
        if smoke is None:
            smoke = request(
                "/api/admin/delivery/smoke-runs",
                method="POST",
                body={"template_id": selected_template_id, "dry_run": DRY_RUN},
            )
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, json.JSONDecodeError, RuntimeError) as error:
        print(f"FAIL delivery-smoke {error}")
        return 1

    validation = response["validation"]
    if not validation.get("valid"):
        print("FAIL delivery validation", "; ".join(validation.get("errors") or []))
        return 1

    failed = [check for check in smoke.get("checks") or [] if not check.get("ok")]
    for check in smoke.get("checks") or []:
        status = "PASS" if check.get("ok") else "FAIL"
        print(f"{status} {check.get('name')} - {check.get('detail')}")

    print(
        f"SUMMARY template={TEMPLATE_CODE} mode={'dry_run' if DRY_RUN else 'apply'} "
        f"apply={response['apply']['status']} smoke={smoke['status']} "
        f"checks={len(smoke.get('checks') or [])}"
    )
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
