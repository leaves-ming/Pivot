#!/usr/bin/env python3
"""Run P3 Agent runtime smoke checks against the local Pivot backend."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any, Dict, List


BACKEND_URL = (
    os.getenv("PIVOT_AGENT_BACKEND_URL")
    or os.getenv("PIVOT_BACKEND_URL")
    or "http://127.0.0.1:8080"
).rstrip("/")
TENANT_ID = os.getenv("PIVOT_AGENT_TENANT_ID", "00000000-0000-0000-0000-000000000101")
USER_ID = os.getenv("PIVOT_AGENT_USER_ID", "00000000-0000-0000-0000-000000009001")
ROLE_CODES = os.getenv("PIVOT_AGENT_ROLE_CODES", "customer_admin")
TIMEOUT_SECONDS = float(os.getenv("PIVOT_AGENT_TIMEOUT_SECONDS", "30"))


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
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {error.code} {path}: {detail}") from error
    return payload["data"]


def create_run(body: Dict[str, Any]) -> Dict[str, Any]:
    return request("/api/admin/agents/runs", method="POST", body=body)


def resume_run(agent_run_id: str, approved: bool, note: str) -> Dict[str, Any]:
    return request(
        f"/api/admin/agents/runs/{agent_run_id}/resume",
        method="POST",
        body={"approved": approved, "note": note},
    )


def cancel_run(agent_run_id: str) -> Dict[str, Any]:
    return request(f"/api/admin/agents/runs/{agent_run_id}/cancel", method="POST")


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def smoke_rag_tool() -> Dict[str, Any]:
    response = create_run(
        {
            "input": "根据培训资料查找请假政策",
            "intent": "rag",
            "budget": {
                "max_steps": 8,
                "max_tool_calls": 3,
                "max_cost_cents": 100,
                "max_latency_ms": 30000,
            },
        }
    )
    run = response["detail"]["run"]
    trace = response["detail"].get("trace") or []
    assert_true(run["status"] == "succeeded", f"RAG run status was {run['status']}")
    assert_true(response.get("tool_response") is not None, "RAG run did not execute a tool")
    assert_true(any(event.get("event_type") == "agent.tool_call" for event in trace), "missing tool trace")
    return {"name": "agent_rag_tool", "agent_run_id": run["id"], "status": run["status"]}


def smoke_high_risk_approval() -> Dict[str, Any]:
    response = create_run(
        {
            "input": "create a placeholder GitHub write request",
            "intent": "tool_call",
            "tool_code": "github_write_placeholder",
            "tool_input": {"operation": "create_issue", "repo": "pivot/demo"},
        }
    )
    run = response["detail"]["run"]
    approval = response.get("approval_request")
    assert_true(run["status"] == "waiting_approval", f"approval run status was {run['status']}")
    assert_true(approval is not None, "approval_request missing")
    assert_true(approval["tool_code"] == "github_write_placeholder", "unexpected approval tool")

    resumed = resume_run(run["id"], approved=False, note="agent runtime smoke rejection")
    resumed_run = resumed["detail"]["run"]
    assert_true(resumed_run["status"] == "succeeded", f"rejected run status was {resumed_run['status']}")
    assert_true(
        "rejected" in str(resumed_run.get("final_answer") or "").lower(),
        "rejected approval final answer missing",
    )
    return {
        "name": "agent_high_risk_approval",
        "agent_run_id": run["id"],
        "status": resumed_run["status"],
    }


def smoke_cancel() -> Dict[str, Any]:
    response = create_run({"input": "这个问题需要转人工处理", "intent": "human_handoff"})
    run = response["detail"]["run"]
    assert_true(run["status"] == "paused", f"handoff run status was {run['status']}")

    cancelled = cancel_run(run["id"])
    cancelled_run = cancelled["detail"]["run"]
    assert_true(cancelled_run["status"] == "cancelled", f"cancelled status was {cancelled_run['status']}")
    return {"name": "agent_cancel", "agent_run_id": run["id"], "status": cancelled_run["status"]}


def main() -> int:
    checks = [smoke_rag_tool, smoke_high_risk_approval, smoke_cancel]
    results: List[Dict[str, Any]] = []
    failures: List[str] = []

    for check in checks:
        try:
            result = check()
            results.append(result)
            print(f"PASS {result['name']} run={result['agent_run_id']} status={result['status']}")
        except (RuntimeError, KeyError, json.JSONDecodeError, urllib.error.URLError) as error:
            failures.append(f"{check.__name__}: {error}")
            print(f"FAIL {check.__name__} - {error}")

    print(f"SUMMARY passed={len(results)} total={len(checks)} backend={BACKEND_URL}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
