#!/usr/bin/env python3
"""Run M1 RAG tenant and resource ACL smoke checks."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


BACKEND_URL = (
    os.getenv("PIVOT_RAG_ACL_BACKEND_URL")
    or os.getenv("PIVOT_BACKEND_URL")
    or "http://127.0.0.1:8080"
).rstrip("/")
TIMEOUT_SECONDS = float(os.getenv("PIVOT_RAG_ACL_TIMEOUT_SECONDS", "20"))
DEMO_DATASET_ID = "00000000-0000-0000-0000-000000006101"


@dataclass(frozen=True)
class AclCase:
    case_id: str
    tenant_id: str
    user_id: str
    role_codes: str
    dataset_ids: List[str]
    expected_status: int
    expected_min_citations: int
    expected_max_citations: Optional[int] = None


CASES = [
    AclCase(
        case_id="customer_admin_can_read_private_demo_dataset",
        tenant_id="00000000-0000-0000-0000-000000000101",
        user_id="00000000-0000-0000-0000-000000009001",
        role_codes="customer_admin",
        dataset_ids=[DEMO_DATASET_ID],
        expected_status=200,
        expected_min_citations=1,
    ),
    AclCase(
        case_id="employee_can_read_acl_granted_private_demo_dataset",
        tenant_id="00000000-0000-0000-0000-000000000101",
        user_id="00000000-0000-0000-0000-000000009002",
        role_codes="employee",
        dataset_ids=[DEMO_DATASET_ID],
        expected_status=200,
        expected_min_citations=1,
    ),
    AclCase(
        case_id="training_manager_without_resource_acl_is_denied",
        tenant_id="00000000-0000-0000-0000-000000000101",
        user_id="00000000-0000-0000-0000-000000009003",
        role_codes="training_manager",
        dataset_ids=[DEMO_DATASET_ID],
        expected_status=403,
        expected_min_citations=0,
    ),
    AclCase(
        case_id="isolated_tenant_cannot_see_demo_chunks",
        tenant_id="00000000-0000-0000-0000-000000000102",
        user_id="00000000-0000-0000-0000-000000009004",
        role_codes="customer_admin",
        dataset_ids=[],
        expected_status=200,
        expected_min_citations=0,
        expected_max_citations=0,
    ),
    AclCase(
        case_id="isolated_tenant_cannot_request_demo_dataset",
        tenant_id="00000000-0000-0000-0000-000000000102",
        user_id="00000000-0000-0000-0000-000000009004",
        role_codes="customer_admin",
        dataset_ids=[DEMO_DATASET_ID],
        expected_status=403,
        expected_min_citations=0,
    ),
]


def post_ask(case: AclCase) -> tuple[int, Dict[str, Any]]:
    body = json.dumps(
        {
            "question": "What is the annual leave policy?",
            "dataset_ids": case.dataset_ids,
            "top_k": 3,
            "rerank": True,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{BACKEND_URL}/api/admin/knowledge/ask",
        data=body,
        method="POST",
        headers={
            "content-type": "application/json",
            "x-pivot-tenant-id": case.tenant_id,
            "x-pivot-user-id": case.user_id,
            "x-pivot-role-codes": case.role_codes,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        payload = json.loads(error.read().decode("utf-8"))
        return error.code, payload


def run_case(case: AclCase) -> Dict[str, Any]:
    try:
        status, payload = post_ask(case)
    except (urllib.error.URLError, json.JSONDecodeError) as error:
        return {
            "case_id": case.case_id,
            "passed": False,
            "failures": [str(error)],
            "status": None,
            "citation_count": 0,
        }

    failures: List[str] = []
    data = payload.get("data") or {}
    citations = data.get("citations") or []
    citation_count = len(citations)
    if status != case.expected_status:
        failures.append(f"expected status {case.expected_status}, got {status}")
    if status == 200 and citation_count < case.expected_min_citations:
        failures.append(
            f"expected at least {case.expected_min_citations} citations, got {citation_count}"
        )
    if (
        status == 200
        and case.expected_max_citations is not None
        and citation_count > case.expected_max_citations
    ):
        failures.append(
            f"expected at most {case.expected_max_citations} citations, got {citation_count}"
        )

    return {
        "case_id": case.case_id,
        "passed": not failures,
        "failures": failures,
        "status": status,
        "citation_count": citation_count,
        "trace_id": data.get("trace_id"),
        "error": payload.get("error"),
    }


def main() -> int:
    results = [run_case(case) for case in CASES]
    passed = sum(1 for result in results if result["passed"])
    for result in results:
        status = "PASS" if result["passed"] else "FAIL"
        failures = "; ".join(result["failures"])
        suffix = f" - {failures}" if failures else ""
        print(
            f"{status} {result['case_id']} "
            f"http={result['status']} citations={result['citation_count']} "
            f"trace={result.get('trace_id') or ''}{suffix}"
        )
    print(f"SUMMARY passed={passed} total={len(results)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
