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
    ) -> None:
        self.rows = rows or []
        self.scalar = scalar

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


def test_tooling_read_routes_match_admin_typed_client_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_tool_row()]),
            FakeResult([_tool_call_row()]),
            FakeResult([_tool_row()]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        tools = test_client.get("/api/admin/tools")
        calls = test_client.get("/api/admin/tools/calls")
        detail = test_client.get("/api/admin/tools/00000000-0000-0000-0000-000000016001")

    assert tools.status_code == 200
    assert tools.json()["data"][0]["code"] == "mock_echo"
    assert tools.json()["data"][0]["approval_policy"] == {"mode": "auto"}
    assert calls.status_code == 200
    assert calls.json()["data"][0]["tool_code"] == "mock_echo"
    assert calls.json()["data"][0]["cost"] == "0.00000000"
    assert "tenant_id" not in calls.json()["data"][0]
    assert detail.status_code == 200
    assert detail.json()["data"]["permission_code"] == "ai:tools:manage"
    assert "FROM ai_tool tool" in session.statements[0]
    assert "FROM ai_tool_call tool_call" in session.statements[1]
    assert "tool_call.tenant_id = CAST(:tenant_id AS uuid)" in session.statements[1]
    assert session.params[0] == {"tenant_id": "00000000-0000-0000-0000-000000000101"}
    assert session.params[1] == {"tenant_id": "00000000-0000-0000-0000-000000000101"}


def test_tooling_create_upserts_tool_and_records_audit() -> None:
    session = FakeSession(
        [
            FakeResult(scalar="00000000-0000-0000-0000-000000016001"),
            FakeResult([_tool_row(name="Updated Echo", timeout_seconds=300)]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/tools",
            json={
                "code": "mock_echo",
                "name": " Updated Echo ",
                "description": "Echoes input",
                "tool_type": "function",
                "input_schema": {
                    "type": "object",
                    "required": ["message"],
                    "properties": {"message": {"type": "string"}},
                },
                "output_schema": {"type": "object"},
                "permission_code": "ai:tools:manage",
                "risk_level": "low",
                "approval_policy": {"mode": "auto"},
                "timeout_seconds": 999,
                "metadata": {"executor": "mock_function"},
                "enabled": True,
            },
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["name"] == "Updated Echo"
    assert data["timeout_seconds"] == 300
    assert "INSERT INTO ai_tool" in session.statements[0]
    assert "ON CONFLICT (tenant_id, code)" in session.statements[0]
    assert "INSERT INTO sys_audit_log" in session.statements[2]
    assert session.params[0] is not None
    assert session.params[0]["name"] == "Updated Echo"
    assert session.params[0]["timeout_seconds"] == 300
    assert session.params[2] is not None
    assert session.params[2]["action"] == "ai.tool.create"


def test_tooling_execute_checks_tool_permission_and_records_call() -> None:
    session = FakeSession(
        [
            FakeResult([_tool_row()]),
            FakeResult(scalar=True),
            FakeResult([_tool_row()]),
            FakeResult(scalar="00000000-0000-0000-0000-000000016101"),
            FakeResult([_tool_call_row(output={"result": "mock_echo executed", "echo": {}})]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/tools/00000000-0000-0000-0000-000000016001/execute",
            json={"input": {"message": "hello"}, "approved_by": None, "metadata": {}},
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["approval_required"] is False
    assert data["tool_call"]["status"] == "succeeded"
    assert data["output"]["result"] == "mock_echo executed"
    assert "SELECT EXISTS" in session.statements[1]
    assert session.params[1] is not None
    assert session.params[1]["permission_code"] == "ai:tools:manage"
    assert "INSERT INTO ai_tool_call" in session.statements[3]
    assert session.params[3] is not None
    assert session.params[3]["cost"] == "0"
    assert "INSERT INTO sys_audit_log" in session.statements[5]
    assert session.params[5] is not None
    assert session.params[5]["action"] == "ai.tool.execute"


def test_tooling_execute_denies_missing_dynamic_tool_permission() -> None:
    session = FakeSession(
        [
            FakeResult([_tool_row(permission_code="ai:tool:restricted")]),
            FakeResult(scalar=False),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/tools/00000000-0000-0000-0000-000000016001/execute",
            json={"input": {"message": "hello"}, "approved_by": None, "metadata": {}},
        )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"
    assert "INSERT INTO ai_tool_call" not in "\n".join(session.statements)
    assert session.params[1] is not None
    assert session.params[1]["permission_code"] == "ai:tool:restricted"


def test_tooling_invalid_and_not_found_errors_match_contract_envelope() -> None:
    create_session = FakeSession([])
    create_app_instance = _app_with_session(create_session)
    with TestClient(create_app_instance) as test_client:
        invalid = test_client.post(
            "/api/admin/tools",
            json={
                "code": "BadTool",
                "name": "Bad Tool",
                "tool_type": "function",
                "input_schema": {},
                "output_schema": {},
                "permission_code": "ai:tools:manage",
                "risk_level": "low",
            },
        )

    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "invalid_tool_request"
    assert create_session.statements == []

    missing_session = FakeSession([FakeResult([])])
    missing_app = _app_with_session(missing_session)
    with TestClient(missing_app) as test_client:
        missing = test_client.get("/api/admin/tools/00000000-0000-0000-0000-000000016099")

    assert missing.status_code == 404
    assert missing.json()["error"] == {
        "code": "tool_registry_not_found",
        "message": "tool was not found",
    }


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _tool_row(
    *,
    name: str = "Mock Echo",
    permission_code: str = "ai:tools:manage",
    timeout_seconds: int = 10,
) -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000016001",
        "code": "mock_echo",
        "name": name,
        "description": "Echoes input",
        "tool_type": "function",
        "input_schema": {
            "type": "object",
            "required": ["message"],
            "properties": {"message": {"type": "string"}},
        },
        "output_schema": {"type": "object"},
        "permission_code": permission_code,
        "risk_level": "low",
        "approval_policy": {"mode": "auto"},
        "timeout_seconds": timeout_seconds,
        "metadata": {"executor": "mock_function"},
        "enabled": True,
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }


def _tool_call_row(
    *,
    output: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000016101",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "tool_id": "00000000-0000-0000-0000-000000016001",
        "tool_code": "mock_echo",
        "tool_name": "Mock Echo",
        "status": "succeeded",
        "input": {"message": "hello"},
        "output": output or {"result": "mock_echo executed", "echo": {"message": "hello"}},
        "risk_result": {
            "risk_level": "low",
            "approval_required": False,
            "approved": False,
            "approved_by": None,
        },
        "approved_by": None,
        "cost": "0.00000000",
        "latency_ms": 1,
        "error_message": None,
        "metadata": {},
        "created_at": "2026-06-27T00:00:00+00:00",
        "finished_at": "2026-06-27T00:00:01+00:00",
    }
