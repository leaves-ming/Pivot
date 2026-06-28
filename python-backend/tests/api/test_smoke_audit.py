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

    def first(self) -> Optional[Mapping[str, Any]]:
        return self.rows[0] if self.rows else None

    def one(self) -> Mapping[str, Any]:
        return self.rows[0]


class FakeSession:
    def __init__(self, results: Optional[list[FakeResult]] = None) -> None:
        self.results = results or []
        self.statements: list[str] = []
        self.params: list[Optional[Mapping[str, Any]]] = []

    async def execute(
        self,
        statement: object,
        params: Optional[Mapping[str, Any]] = None,
    ) -> FakeResult:
        self.statements.append(str(statement))
        self.params.append(params)
        if self.results:
            return self.results.pop(0)
        return FakeResult()


def test_admin_audit_mock_writes_audit_event_and_keeps_api_shape() -> None:
    session = FakeSession()
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction

    with TestClient(app) as test_client:
        response = test_client.post("/api/admin/audit/mock")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["tenant_id"] == "00000000-0000-0000-0000-000000000101"
    assert data["actor_user_id"] == "00000000-0000-0000-0000-000000009001"
    assert data["action"] == "ai.audit.mock"
    assert data["outcome"] == "success"
    assert data["trace_id"] == "trace-demo"
    assert "INSERT INTO sys_audit_log" in session.statements[0]
    assert session.params[0] is not None
    assert session.params[0]["action"] == "ai.audit.mock"


def _job_row(
    *,
    job_id: str,
    status: str,
    retry_count: int,
    locked_by: Optional[str],
    heartbeat_recorded: bool = True,
) -> Mapping[str, Any]:
    return {
        "id": job_id,
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "job_type": "parser_job" if job_id.endswith("1001") else "embedding_job",
        "queue": "default",
        "status": status,
        "retry_count": retry_count,
        "max_retries": 2,
        "locked_by": locked_by,
        "heartbeat_recorded": heartbeat_recorded,
    }


def test_admin_jobs_mock_runs_scheduler_flow_and_writes_audit_event() -> None:
    worker_id = "pivot-backend-dev-worker"
    session = FakeSession(
        [
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001001",
                        status="queued",
                        retry_count=0,
                        locked_by=None,
                        heartbeat_recorded=False,
                    )
                ]
            ),
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001001",
                        status="running",
                        retry_count=0,
                        locked_by=worker_id,
                    )
                ]
            ),
            FakeResult(),
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001001",
                        status="succeeded",
                        retry_count=0,
                        locked_by=None,
                    )
                ]
            ),
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001002",
                        status="queued",
                        retry_count=0,
                        locked_by=None,
                        heartbeat_recorded=False,
                    )
                ]
            ),
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001002",
                        status="running",
                        retry_count=0,
                        locked_by=worker_id,
                    )
                ]
            ),
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001002",
                        status="running",
                        retry_count=0,
                        locked_by=worker_id,
                    )
                ]
            ),
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001002",
                        status="queued",
                        retry_count=1,
                        locked_by=None,
                    )
                ]
            ),
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001002",
                        status="running",
                        retry_count=1,
                        locked_by=worker_id,
                    )
                ]
            ),
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001002",
                        status="running",
                        retry_count=1,
                        locked_by=worker_id,
                    )
                ]
            ),
            FakeResult(
                [
                    _job_row(
                        job_id="00000000-0000-0000-0000-000000001002",
                        status="dead_letter",
                        retry_count=2,
                        locked_by=None,
                    )
                ]
            ),
            FakeResult(),
            FakeResult(
                [
                    {
                        "id": "00000000-0000-0000-0000-000000009901",
                        "job_id": "00000000-0000-0000-0000-000000001002",
                        "reason": "permanent embedding provider error",
                    }
                ]
            ),
            FakeResult(),
        ]
    )
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction

    with TestClient(app) as test_client:
        response = test_client.post("/api/admin/jobs/mock")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["contract"] == {
        "queue": "default",
        "job_type": "parser_job",
        "worker_id": worker_id,
    }
    assert data["reserved_job_types"] == [
        "parser_job",
        "embedding_job",
        "media_job",
        "eval_job",
    ]
    assert data["completed"]["status"] == "succeeded"
    assert data["retry_job"]["status"] == "queued"
    assert data["dead_letter_job"]["status"] == "dead_letter"
    assert data["dead_letter"]["reason"] == "permanent embedding provider error"
    assert "INSERT INTO sys_job_dead_letter" in session.statements[-3]
    assert "FROM sys_job_dead_letter" in session.statements[-2]
    assert "INSERT INTO sys_audit_log" in session.statements[-1]
    assert session.params[-1] is not None
    assert session.params[-1]["action"] == "sys.job.mock"
