#!/usr/bin/env python3
"""Run a small M1 RAG smoke eval against the local Pivot backend."""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


BACKEND_URL = (
    os.getenv("PIVOT_RAG_EVAL_BACKEND_URL")
    or os.getenv("PIVOT_BACKEND_URL")
    or "http://127.0.0.1:8080"
).rstrip("/")
TENANT_ID = os.getenv("PIVOT_RAG_EVAL_TENANT_ID", "00000000-0000-0000-0000-000000000101")
USER_ID = os.getenv("PIVOT_RAG_EVAL_USER_ID", "00000000-0000-0000-0000-000000009001")
TOP_K = int(os.getenv("PIVOT_RAG_EVAL_TOP_K", "5"))
TIMEOUT_SECONDS = float(os.getenv("PIVOT_RAG_EVAL_TIMEOUT_SECONDS", "20"))
REPORT_PATH = os.getenv("PIVOT_RAG_EVAL_REPORT_PATH")


@dataclass(frozen=True)
class RagSmokeCase:
    case_id: str
    question: str
    expected_terms: List[str]


CASES = [
    RagSmokeCase("leave_policy", "What is the annual leave policy?", ["annual leave"]),
    RagSmokeCase("manager_approval", "Who approves leave booking?", ["manager approval"]),
    RagSmokeCase("travel_booking", "What is required before travel booking?", ["travel booking"]),
    RagSmokeCase("hr_ack", "Who acknowledges annual leave booking?", ["hr acknowledgement"]),
    RagSmokeCase("password_rotation", "What training covers password rotation?", ["password rotation"]),
    RagSmokeCase("security_training", "What security training is required?", ["security training"]),
    RagSmokeCase("ninety_days", "How often is password rotation training required?", ["ninety day"]),
    RagSmokeCase("employee_training", "Who must complete the mandatory training?", ["employees"]),
    RagSmokeCase("receipt_reimbursement", "What is needed for receipt reimbursement?", ["receipt"]),
    RagSmokeCase("finance_review", "Who reviews reimbursement before payment?", ["finance review"]),
]


def ask(question: str) -> Dict[str, Any]:
    body = json.dumps({"question": question, "top_k": TOP_K, "rerank": True}).encode("utf-8")
    request = urllib.request.Request(
        f"{BACKEND_URL}/api/admin/knowledge/ask",
        data=body,
        method="POST",
        headers={
            "content-type": "application/json",
            "x-pivot-tenant-id": TENANT_ID,
            "x-pivot-user-id": USER_ID,
        },
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload["data"]


def validate(case: RagSmokeCase, data: Dict[str, Any], elapsed_ms: int) -> Dict[str, Any]:
    failures: List[str] = []
    answer = str(data.get("answer") or "")
    citations = data.get("citations") or []
    trace_id = str(data.get("trace_id") or "")
    rag_run_id = str(data.get("rag_run_id") or "")
    run_id = str(data.get("run_id") or "")
    conversation_id = str(data.get("conversation_id") or "")
    retrieval = data.get("retrieval") or {}

    if not answer.strip():
        failures.append("empty answer")
    if not citations:
        failures.append("missing citations")
    if not trace_id:
        failures.append("missing trace_id")
    if not rag_run_id:
        failures.append("missing rag_run_id")
    if not run_id:
        failures.append("missing run_id")
    if not conversation_id:
        failures.append("missing conversation_id")

    citation_labels = [str(citation.get("label") or "") for citation in citations]
    if citations and not any(label and label in answer for label in citation_labels):
        failures.append("answer does not contain returned citation label")
    if not re.search(r"\[\d+\]", answer):
        failures.append("answer does not contain citation marker")

    combined = " ".join(
        [
            answer,
            *[
                " ".join(
                    [
                        str(citation.get("document_title") or ""),
                        str(citation.get("section_path") or ""),
                        str(citation.get("snippet") or ""),
                    ]
                )
                for citation in citations
            ],
        ]
    ).lower()
    for term in case.expected_terms:
        if term.lower() not in combined:
            failures.append(f"missing expected term: {term}")

    return {
        "case_id": case.case_id,
        "question": case.question,
        "passed": not failures,
        "failures": failures,
        "elapsed_ms": elapsed_ms,
        "backend_latency_ms": data.get("latency_ms"),
        "trace_id": trace_id,
        "rag_run_id": rag_run_id,
        "run_id": run_id,
        "conversation_id": conversation_id,
        "citation_count": len(citations),
        "retrieval": {
            "vector_status": retrieval.get("vector_status"),
            "returned_hit_count": retrieval.get("returned_hit_count"),
        },
    }


def run_case(case: RagSmokeCase) -> Dict[str, Any]:
    started = time.monotonic()
    try:
        data = ask(case.question)
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return validate(case, data, elapsed_ms)
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, json.JSONDecodeError) as error:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return {
            "case_id": case.case_id,
            "question": case.question,
            "passed": False,
            "failures": [str(error)],
            "elapsed_ms": elapsed_ms,
            "citation_count": 0,
        }


def main() -> int:
    results = [run_case(case) for case in CASES]
    passed = sum(1 for result in results if result["passed"])
    total = len(results)

    for result in results:
        status = "PASS" if result["passed"] else "FAIL"
        failures = "; ".join(result.get("failures") or [])
        suffix = f" - {failures}" if failures else ""
        print(
            f"{status} {result['case_id']} "
            f"citations={result.get('citation_count', 0)} "
            f"elapsed_ms={result.get('elapsed_ms')} "
            f"trace={result.get('trace_id', '')}{suffix}"
        )

    report = {
        "backend_url": BACKEND_URL,
        "tenant_id": TENANT_ID,
        "user_id": USER_ID,
        "passed": passed,
        "total": total,
        "pass_rate": passed / total if total else 0,
        "results": results,
    }
    if REPORT_PATH:
        with open(REPORT_PATH, "w", encoding="utf-8") as report_file:
            json.dump(report, report_file, indent=2, sort_keys=True)
            report_file.write("\n")

    print(f"SUMMARY passed={passed} total={total} pass_rate={passed / total:.2%}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
