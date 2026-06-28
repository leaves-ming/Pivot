from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any, Mapping, Optional, cast

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.app import create_app
from pivot.api.deps import request_transaction
from pivot.settings import Settings


class FakeResult:
    def __init__(self, rows: Optional[list[Mapping[str, Any]]] = None) -> None:
        self.rows = rows or []

    def mappings(self) -> FakeResult:
        return self

    def all(self) -> list[Mapping[str, Any]]:
        return self.rows

    def first(self) -> Optional[Mapping[str, Any]]:
        return self.rows[0] if self.rows else None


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


def test_admin_audit_events_list_keeps_envelope_and_filters_by_tenant() -> None:
    session = FakeSession([FakeResult([_audit_row()])])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get(
            "/api/admin/audit/events?action=ai.audit.mock&resource_type=ai_run&outcome=success"
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data == [
        {
            "id": "00000000-0000-0000-0000-00000000a001",
            "tenant_id": "00000000-0000-0000-0000-000000000101",
            "actor_user_id": "00000000-0000-0000-0000-000000009001",
            "actor_type": "user",
            "action": "ai.audit.mock",
            "resource_type": "ai_run",
            "resource_id": "00000000-0000-0000-0000-00000000b001",
            "outcome": "success",
            "request_id": "req-demo",
            "trace_id": "trace-demo",
            "metadata": {"source": "test"},
            "created_at": "2026-06-26T00:00:00+00:00",
        }
    ]
    assert "FROM sys_audit_log" in session.statements[0]
    assert session.params[0] == {
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "action": "ai.audit.mock",
        "resource_type": "ai_run",
        "resource_id": None,
        "outcome": "success",
        "limit": 50,
        "offset": 0,
    }


def test_admin_audit_event_detail_returns_not_found_for_cross_tenant_miss() -> None:
    session = FakeSession([FakeResult([])])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/audit/events/00000000-0000-0000-0000-00000000a002")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert "tenant_id = CAST(:tenant_id AS uuid)" in session.statements[0]
    assert session.params[0] == {
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "event_id": "00000000-0000-0000-0000-00000000a002",
    }


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _audit_row() -> dict[str, object]:
    return {
        "id": "00000000-0000-0000-0000-00000000a001",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "actor_user_id": "00000000-0000-0000-0000-000000009001",
        "actor_type": "user",
        "action": "ai.audit.mock",
        "resource_type": "ai_run",
        "resource_id": "00000000-0000-0000-0000-00000000b001",
        "outcome": "success",
        "request_id": "req-demo",
        "trace_id": "trace-demo",
        "metadata": {"source": "test"},
        "created_at": "2026-06-26T00:00:00+00:00",
    }
