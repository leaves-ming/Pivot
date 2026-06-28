from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any, Mapping, Optional, cast

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.app import create_app
from pivot.api.deps import request_transaction
from pivot.settings import Settings


class FakeResult:
    def __init__(
        self,
        rows: Optional[list[Mapping[str, Any]]] = None,
        scalar: Optional[object] = None,
        rowcount: int = 0,
    ) -> None:
        self.rows = rows or []
        self.scalar = scalar
        self.rowcount = rowcount

    def mappings(self) -> FakeResult:
        return self

    def all(self) -> list[Mapping[str, Any]]:
        return self.rows

    def first(self) -> Optional[Mapping[str, Any]]:
        return self.rows[0] if self.rows else None

    def scalar_one_or_none(self) -> Optional[object]:
        return self.scalar


class FakeSession:
    def __init__(self, results: list[FakeResult]) -> None:
        self.results = results
        self.statements: list[str] = []
        self.params: list[Optional[Mapping[str, Any]]] = []

    async def execute(
        self,
        statement: object,
        params: Optional[Mapping[str, Any]] = None,
    ) -> FakeResult:
        self.statements.append(str(statement))
        self.params.append(params)
        return self.results.pop(0)


def test_agent_run_read_routes_keep_admin_and_workspace_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_agent_run_row()]),
            FakeResult([_agent_run_row()]),
            FakeResult([_trace_event_row()]),
            FakeResult([_agent_run_row()]),
            FakeResult([_agent_run_row()]),
            FakeResult([_trace_event_row()]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        admin_list_response = test_client.get("/api/admin/agents/runs")
        admin_detail_response = test_client.get(
            "/api/admin/agents/runs/00000000-0000-0000-0000-00000000a101"
        )
        workspace_list_response = test_client.get("/api/agent/runs")
        workspace_detail_response = test_client.get(
            "/api/agent/runs/00000000-0000-0000-0000-00000000a101"
        )

    assert admin_list_response.status_code == 200
    assert admin_list_response.json()["data"][0]["id"] == "00000000-0000-0000-0000-00000000a101"
    assert admin_detail_response.status_code == 200
    admin_detail = admin_detail_response.json()["data"]
    assert admin_detail["run"]["intent"] == "answer-customer"
    assert admin_detail["trace"][0]["event_type"] == "agent.run.started"
    assert workspace_list_response.status_code == 200
    assert workspace_detail_response.status_code == 200
    assert "FROM ai_agent_run" in session.statements[0]
    assert "FROM ai_agent_trace" in session.statements[2]
    assert "FROM ai_agent_run" in session.statements[3]
    assert "FROM ai_agent_trace" in session.statements[5]
    assert session.params[0] == {"tenant_id": "00000000-0000-0000-0000-000000000101"}
    assert session.params[1] == {
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "agent_run_id": "00000000-0000-0000-0000-00000000a101",
    }


def test_admin_agent_approvals_route_lists_waiting_approval_queue() -> None:
    session = FakeSession([FakeResult([_approval_queue_row()])])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/agents/approvals")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data[0]["agent_run_id"] == "00000000-0000-0000-0000-00000000a101"
    assert data[0]["agent_code"] == "training_agent"
    assert data[0]["pending_action"]["tool_code"] == "feishu_notify"
    assert data[0]["requested_input_schema"]["required"] == ["approved"]
    assert "resume_token_hash" not in data[0]
    assert "FROM ai_agent_run agent_run" in session.statements[0]
    assert "FROM ai_run_pause" in session.statements[0]
    assert session.params[0] == {"tenant_id": "00000000-0000-0000-0000-000000000101"}


def test_agent_create_run_finishes_without_tool_request() -> None:
    session = FakeSession(
        [
            FakeResult([_agent_row()]),
            FakeResult(scalar="00000000-0000-0000-0000-00000000a301"),
            FakeResult(scalar="00000000-0000-0000-0000-00000000a101"),
            *_empty_results(4),
            FakeResult(scalar="00000000-0000-0000-0000-00000000a501"),
            *_empty_results(8),
            FakeResult([_agent_run_row(final_answer="Agent response for `hello`.")]),
            FakeResult([_trace_event_row(event_type="agent.final_answer", sequence_no=1)]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/agent/runs",
            json={"agent_id": "training_agent", "input": "hello"},
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["detail"]["run"]["status"] == "succeeded"
    assert data["approval_request"] is None
    assert data["intent"]["intent"] == "chat"
    assert "INSERT INTO ai_run" in session.statements[1]
    assert "INSERT INTO ai_agent_run" in session.statements[2]
    assert "UPDATE ai_agent_run" in session.statements[12]


def test_agent_create_run_returns_approval_request_for_side_effect_tool() -> None:
    session = FakeSession(
        [
            FakeResult([_agent_row()]),
            FakeResult(scalar="00000000-0000-0000-0000-00000000a301"),
            FakeResult(scalar="00000000-0000-0000-0000-00000000a101"),
            *_empty_results(4),
            FakeResult(scalar="00000000-0000-0000-0000-00000000a501"),
            *_empty_results(3),
            FakeResult(scalar="00000000-0000-0000-0000-00000000a502"),
            *_empty_results(9),
            FakeResult(
                [_agent_run_row(status="waiting_approval", pending_action=_pending_action())]
            ),
            FakeResult([_trace_event_row(event_type="agent.approval_requested", sequence_no=1)]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/agents/runs",
            json={
                "agent_id": "training_agent",
                "input": "send notification",
                "tool_code": "feishu_notify",
                "tool_input": {"chat_id": "oc_demo", "message": "hello"},
            },
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["detail"]["run"]["status"] == "waiting_approval"
    assert data["approval_request"]["tool_code"] == "feishu_notify"
    assert data["approval_request"]["resume_token"].startswith("resume-")
    assert "INSERT INTO ai_run_pause" in session.statements[14]
    assert "UPDATE ai_run" in session.statements[16]
    assert "INSERT INTO sys_audit_log" in session.statements[-1]
    assert session.params[-1] is not None
    assert session.params[-1]["action"] == "ai.agent.run.create"


def test_admin_resume_agent_run_approves_pending_action() -> None:
    session = FakeSession(
        [
            FakeResult(
                [_agent_run_row(status="waiting_approval", pending_action=_pending_action())]
            ),
            FakeResult([_trace_event_row()]),
            FakeResult(scalar=True),
            *_empty_results(12),
            FakeResult([_agent_run_row(final_answer="Tool action completed.")]),
            FakeResult([_trace_event_row(event_type="agent.final_answer", sequence_no=2)]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/agents/runs/00000000-0000-0000-0000-00000000a101/resume",
            json={"approved": True, "resume_token": "resume-token", "note": "ok"},
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["detail"]["run"]["status"] == "succeeded"
    assert data["tool_response"]["output"]["approved_by"] == "00000000-0000-0000-0000-000000009001"
    assert "SELECT EXISTS" in session.statements[2]
    assert "UPDATE ai_run_pause" in session.statements[5]
    assert session.params[6] is not None
    assert session.params[6]["payload"] == '{"status_reason": "resume_approved"}'
    assert "INSERT INTO sys_audit_log" in session.statements[-1]
    assert session.params[-1] is not None
    assert session.params[-1]["action"] == "ai.agent.run.resume"


def test_admin_cancel_agent_run_updates_records_and_audit() -> None:
    session = FakeSession(
        [
            FakeResult([_agent_run_row(status="running")]),
            FakeResult([_trace_event_row()]),
            *_empty_results(7),
            FakeResult([_agent_run_row(status="cancelled", final_answer="Run cancelled.")]),
            FakeResult([_trace_event_row(event_type="agent.cancelled", sequence_no=2)]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/agents/runs/00000000-0000-0000-0000-00000000a101/cancel"
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["detail"]["run"]["status"] == "cancelled"
    assert "UPDATE ai_provider_call_lease" in session.statements[2]
    assert "UPDATE ai_run" in session.statements[3]
    assert "INSERT INTO ai_agent_queue_outbox" in session.statements[6]
    assert "INSERT INTO sys_audit_log" in session.statements[-1]
    assert session.params[-1] is not None
    assert session.params[-1]["action"] == "ai.agent.run.cancel"


def test_agent_run_detail_not_found_uses_contract_error_code() -> None:
    session = FakeSession([FakeResult([])])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/agents/runs/00000000-0000-0000-0000-00000000ffff")

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "agent_not_found",
        "message": "agent run was not found",
    }
    assert len(session.statements) == 1


def test_provider_call_lease_admin_routes_keep_frontend_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_lease_row()]),
            FakeResult(rowcount=2),
            FakeResult(),
            FakeResult(scalar="lease-1"),
            FakeResult([_lease_row(status="cancelling")]),
            FakeResult(),
        ]
    )
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction

    with TestClient(app) as test_client:
        list_response = test_client.get("/api/admin/agents/provider-call-leases")
        expire_response = test_client.post("/api/admin/agents/provider-call-leases/expire-stale")
        cancel_response = test_client.post("/api/admin/agents/provider-call-leases/lease-1/cancel")

    assert list_response.status_code == 200
    list_data = list_response.json()["data"]
    assert list_data[0]["id"] == "lease-1"
    assert list_data[0]["metadata"]["prompt"] == "[redacted]"

    assert expire_response.status_code == 200
    assert expire_response.json()["data"] == {"expired_count": 2}

    assert cancel_response.status_code == 200
    cancel_data = cancel_response.json()["data"]
    assert cancel_data["lease"]["id"] == "lease-1"
    assert cancel_data["lease"]["status"] == "cancelling"


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _agent_run_row(
    status: str = "succeeded",
    final_answer: Optional[str] = "ok",
    pending_action: Optional[dict[str, object]] = None,
) -> dict[str, object]:
    return {
        "id": "00000000-0000-0000-0000-00000000a101",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "agent_id": "00000000-0000-0000-0000-00000000a201",
        "run_id": "00000000-0000-0000-0000-00000000a301",
        "status": status,
        "intent": "answer-customer",
        "input": {"text": "hello"},
        "output": {"answer": "ok"},
        "current_step": 1,
        "final_answer": final_answer,
        "pending_action": pending_action or {},
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
        "finished_at": "2026-06-27T00:00:01+00:00",
    }


def _trace_event_row(
    event_type: str = "agent.run.started",
    sequence_no: int = 1,
) -> dict[str, object]:
    return {
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "id": f"00000000-0000-0000-0000-00000000a40{sequence_no}",
        "agent_run_id": "00000000-0000-0000-0000-00000000a101",
        "run_id": "00000000-0000-0000-0000-00000000a301",
        "step_id": None,
        "sequence_no": sequence_no,
        "event_type": event_type,
        "payload": {"intent": "answer-customer"},
        "created_at": "2026-06-27T00:00:00+00:00",
    }


def _agent_row() -> dict[str, object]:
    return {
        "id": "00000000-0000-0000-0000-00000000a201",
        "code": "training_agent",
        "name": "Training Agent",
        "description": None,
        "system_prompt": "Help with training workflows",
        "enabled": True,
        "memory_policy": {},
        "budget_policy": {},
        "model_route_policy": {},
        "tool_count": 2,
        "skill_count": 0,
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }


def _pending_action() -> dict[str, object]:
    return {
        "tool_code": "feishu_notify",
        "tool_input": {"chat_id": "oc_demo", "message": "hello"},
        "step_id": "00000000-0000-0000-0000-00000000a502",
    }


def _approval_queue_row() -> dict[str, object]:
    return {
        "id": "00000000-0000-0000-0000-00000000a601",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "agent_id": "00000000-0000-0000-0000-00000000a201",
        "agent_code": "training_agent",
        "agent_name": "Training Agent",
        "run_id": "00000000-0000-0000-0000-00000000a301",
        "agent_run_id": "00000000-0000-0000-0000-00000000a101",
        "status": "waiting_approval",
        "intent": "tool_call",
        "pending_action": _pending_action(),
        "pause_id": "00000000-0000-0000-0000-00000000a601",
        "step_id": "00000000-0000-0000-0000-00000000a502",
        "pause_reason": "approval_required",
        "requested_input_schema": {
            "type": "object",
            "required": ["approved"],
            "properties": {"approved": {"type": "boolean"}},
        },
        "expires_at": "2026-06-28T00:00:00+00:00",
        "requested_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:01+00:00",
    }


def _empty_results(count: int) -> list[FakeResult]:
    return [FakeResult() for _ in range(count)]


def _lease_row(status: str = "active") -> dict[str, object]:
    return {
        "id": "lease-1",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "run_id": "run-1",
        "agent_run_id": None,
        "step_id": None,
        "model_profile_id": None,
        "provider_type": "openai",
        "provider_request_id": None,
        "lease_owner": "agent-runtime-sync",
        "status": status,
        "heartbeat_at": "2026-06-26T00:00:00+00:00",
        "expires_at": "2026-06-26T00:05:00+00:00",
        "cancel_requested_at": None,
        "completed_at": None,
        "error_message": None,
        "metadata": {"prompt": "do not expose", "route": "agent.default"},
        "created_at": "2026-06-26T00:00:00+00:00",
        "updated_at": "2026-06-26T00:00:00+00:00",
    }
