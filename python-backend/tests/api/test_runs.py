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

    def one(self) -> Mapping[str, Any]:
        return self.rows[0]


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


def test_admin_runs_lists_recent_runs_with_api_shape() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "run-1",
                        "run_type": "rag",
                        "status": "succeeded",
                        "trace_id": "trace-1",
                    }
                ]
            )
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/runs")

    assert response.status_code == 200
    assert response.json()["data"] == [
        {
            "id": "run-1",
            "run_type": "rag",
            "status": "succeeded",
            "trace_id": "trace-1",
        }
    ]
    assert "FROM ai_run" in session.statements[0]
    assert session.params[0] == {"tenant_id": "00000000-0000-0000-0000-000000000101"}


def test_admin_run_graph_mock_creates_graph_and_writes_audit_event() -> None:
    session = FakeSession(
        [
            FakeResult([_run_row(status="queued")]),
            FakeResult([_event_row(event_type="run_created", sequence_no=1)]),
            FakeResult([_run_row(status="running")]),
            FakeResult([_step_row(status="running")]),
            FakeResult([_event_row(event_type="step_started", sequence_no=2)]),
            FakeResult([_step_row(status="succeeded")]),
            FakeResult([_event_row(event_type="model_call_completed", sequence_no=3)]),
            FakeResult([_run_row(status="succeeded")]),
            FakeResult([_event_row(event_type="run_succeeded", sequence_no=4)]),
            FakeResult([_run_row(status="succeeded")]),
            FakeResult([_step_row(status="succeeded")]),
            FakeResult(
                [
                    _event_row(event_type="run_created", sequence_no=1),
                    _event_row(event_type="step_started", sequence_no=2),
                    _event_row(event_type="model_call_completed", sequence_no=3),
                    _event_row(event_type="run_succeeded", sequence_no=4),
                ]
            ),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post("/api/admin/runs/graph/mock")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["run"]["status"] == "succeeded"
    assert data["steps"][0]["status"] == "succeeded"
    assert [event["event_type"] for event in data["events"]] == [
        "run_created",
        "step_started",
        "model_call_completed",
        "run_succeeded",
    ]
    assert "INSERT INTO ai_run" in session.statements[0]
    assert "INSERT INTO ai_run_step" in session.statements[3]
    assert "UPDATE ai_run" in session.statements[7]
    assert "INSERT INTO sys_audit_log" in session.statements[12]
    assert session.params[12] is not None
    assert session.params[12]["action"] == "ai.run_graph.mock"


def test_admin_run_graph_returns_graph_and_writes_audit_event() -> None:
    session = FakeSession(
        [
            FakeResult([_run_row()]),
            FakeResult([_step_row()]),
            FakeResult([_event_row()]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/runs/00000000-0000-0000-0000-00000000a001/graph")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["run"]["id"] == "00000000-0000-0000-0000-00000000a001"
    assert data["steps"][0]["step_type"] == "model_call"
    assert data["events"][0]["event_type"] == "run_created"
    assert "JOIN ai_run run ON run.id = step.run_id" in session.statements[1]
    assert "JOIN ai_run run ON run.id = event.run_id" in session.statements[2]
    assert "INSERT INTO sys_audit_log" in session.statements[3]
    assert session.params[3] is not None
    assert session.params[3]["action"] == "ai.run_graph.query"


def test_admin_run_graph_not_found_keeps_error_envelope() -> None:
    session = FakeSession([FakeResult([])])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/runs/00000000-0000-0000-0000-00000000a099/graph")

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "run_graph_not_found",
        "message": "run graph was not found",
    }
    assert len(session.statements) == 1


def test_admin_trace_bundle_routes_match_api_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_bundle_summary_row()]),
            FakeResult([_run_row()]),
            FakeResult([_step_row()]),
            FakeResult([_event_row()]),
            FakeResult([_bundle_detail_row()]),
            FakeResult(),
            FakeResult([_bundle_detail_row()]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        list_response = test_client.get("/api/admin/runs/trace-bundles")
        capture_response = test_client.post(
            "/api/admin/runs/00000000-0000-0000-0000-00000000a001/trace-bundle"
        )
        detail_response = test_client.get(
            "/api/admin/runs/trace-bundles/00000000-0000-0000-0000-00000000d001"
        )

    assert list_response.status_code == 200
    assert list_response.json()["data"][0]["bundle_type"] == "run_graph"
    assert capture_response.status_code == 200
    captured = capture_response.json()["data"]
    assert captured["summary"] == {
        "run_type": "rag",
        "run_status": "succeeded",
        "step_count": 1,
        "event_count": 1,
        "event_types": {"run_created": 1},
    }
    assert detail_response.status_code == 200
    assert detail_response.json()["data"]["retention_policy"]["retain_days"] == 30
    assert "FROM ai_trace_bundle" in session.statements[0]
    assert "INSERT INTO ai_trace_bundle" in session.statements[4]
    assert "INSERT INTO sys_audit_log" in session.statements[5]
    assert session.params[5] is not None
    assert session.params[5]["action"] == "ai.trace_bundle.capture"


def test_admin_trace_replay_and_eval_capture_create_records_and_audit_events() -> None:
    session = FakeSession(
        [
            FakeResult([_bundle_detail_row()]),
            FakeResult([_replay_row()]),
            FakeResult(),
            FakeResult([_bundle_detail_row()]),
            FakeResult([_eval_capture_row()]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        replay_response = test_client.post(
            "/api/admin/runs/trace-bundles/00000000-0000-0000-0000-00000000d001/replays",
            json={"config": {"mode": "deterministic"}},
        )
        capture_response = test_client.post(
            "/api/admin/runs/trace-bundles/00000000-0000-0000-0000-00000000d001/eval-captures",
            json={"capture_type": "regression", "expected": {"answer": "ok"}},
        )

    assert replay_response.status_code == 200
    replay = replay_response.json()["data"]
    assert replay["status"] == "planned"
    assert replay["result"]["message"] == "replay execution is queued for a future runtime worker"
    assert capture_response.status_code == 200
    capture = capture_response.json()["data"]
    assert capture["capture_type"] == "regression"
    assert capture["input"]["trace_bundle_id"] == "00000000-0000-0000-0000-00000000d001"
    assert "INSERT INTO ai_trace_replay" in session.statements[1]
    assert "INSERT INTO ai_eval_capture" in session.statements[4]
    assert session.params[2] is not None
    assert session.params[2]["action"] == "ai.trace_replay.create"
    assert session.params[5] is not None
    assert session.params[5]["action"] == "ai.eval_capture.create"


def test_admin_trace_replay_rejects_non_object_config() -> None:
    session = FakeSession([FakeResult([_bundle_detail_row()])])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/runs/trace-bundles/00000000-0000-0000-0000-00000000d001/replays",
            json={"config": ["not", "object"]},
        )

    assert response.status_code == 400
    assert response.json()["error"] == {
        "code": "invalid_trace_request",
        "message": "config must be a JSON object",
    }
    assert len(session.statements) == 1


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _run_row(status: str = "succeeded") -> dict[str, object]:
    return {
        "id": "00000000-0000-0000-0000-00000000a001",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "run_type": "rag",
        "status": status,
        "trace_id": "trace-1",
    }


def _step_row(status: str = "succeeded") -> dict[str, object]:
    return {
        "id": "00000000-0000-0000-0000-00000000b001",
        "run_id": "00000000-0000-0000-0000-00000000a001",
        "parent_step_id": None,
        "step_type": "model_call",
        "status": status,
    }


def _event_row(event_type: str = "run_created", sequence_no: int = 1) -> dict[str, object]:
    return {
        "id": f"00000000-0000-0000-0000-00000000c00{sequence_no}",
        "run_id": "00000000-0000-0000-0000-00000000a001",
        "step_id": None,
        "sequence_no": sequence_no,
        "event_type": event_type,
    }


def _bundle_summary_row() -> dict[str, object]:
    return {
        "id": "00000000-0000-0000-0000-00000000d001",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "run_id": "00000000-0000-0000-0000-00000000a001",
        "trace_id": "trace-1",
        "bundle_type": "run_graph",
        "status": "captured",
        "summary": {"event_count": 1},
        "captured_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }


def _bundle_detail_row() -> dict[str, object]:
    return {
        **_bundle_summary_row(),
        "summary": {
            "run_type": "rag",
            "run_status": "succeeded",
            "step_count": 1,
            "event_count": 1,
            "event_types": {"run_created": 1},
        },
        "graph": {
            "run": _run_row(),
            "steps": [_step_row()],
            "events": [_event_row()],
        },
        "retention_policy": {"class": "production_trace", "retain_days": 30},
        "captured_by": "00000000-0000-0000-0000-000000009001",
    }


def _replay_row() -> dict[str, object]:
    return {
        "id": "00000000-0000-0000-0000-00000000e001",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "trace_bundle_id": "00000000-0000-0000-0000-00000000d001",
        "source_run_id": "00000000-0000-0000-0000-00000000a001",
        "replay_run_id": None,
        "status": "planned",
        "config": {"mode": "deterministic"},
        "result": {"message": "replay execution is queued for a future runtime worker"},
        "requested_by": "00000000-0000-0000-0000-000000009001",
        "started_at": None,
        "finished_at": None,
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }


def _eval_capture_row() -> dict[str, object]:
    return {
        "id": "00000000-0000-0000-0000-00000000f001",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "trace_bundle_id": "00000000-0000-0000-0000-00000000d001",
        "eval_dataset_id": None,
        "eval_case_id": None,
        "eval_run_id": None,
        "capture_type": "regression",
        "status": "draft",
        "input": {
            "trace_bundle_id": "00000000-0000-0000-0000-00000000d001",
            "run_id": "00000000-0000-0000-0000-00000000a001",
            "trace_id": "trace-1",
            "summary": {"event_count": 1},
        },
        "expected": {"answer": "ok"},
        "metadata": {},
        "created_by": "00000000-0000-0000-0000-000000009001",
        "applied_at": None,
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }
