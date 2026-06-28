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

    def one(self) -> Mapping[str, Any]:
        return self.rows[0]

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


def test_eval_read_routes_match_admin_typed_client_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_dataset_row()]),
            FakeResult(scalar=True),
            FakeResult([_case_row()]),
            FakeResult([_run_row()]),
            FakeResult([_run_row()]),
            FakeResult([_result_row()]),
            FakeResult([_trend_row()]),
            FakeResult([_run_row()]),
            FakeResult([_result_row()]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        datasets = test_client.get("/api/admin/evals/datasets")
        cases = test_client.get("/api/admin/evals/datasets/dataset-1/cases")
        runs = test_client.get("/api/admin/evals/runs")
        detail = test_client.get("/api/admin/evals/runs/run-1")
        trends = test_client.get("/api/admin/evals/trends?dataset_id=dataset-1")
        report = test_client.get("/api/admin/evals/runs/run-1/export?format=json")

    assert datasets.status_code == 200
    assert datasets.json()["data"][0]["code"] == "training_smoke"
    assert cases.status_code == 200
    assert cases.json()["data"][0]["case_type"] == "intent"
    assert runs.status_code == 200
    assert runs.json()["data"][0]["passed_count"] == 1
    assert detail.status_code == 200
    assert detail.json()["data"]["results"][0]["metrics"]["score"] == 1.0
    assert trends.status_code == 200
    assert trends.json()["data"][0]["bucket_date"] == "2026-06-27"
    assert report.status_code == 200
    assert report.json()["data"]["summary"]["dataset_code"] == "training_smoke"
    assert "FROM ai_eval_dataset dataset" in session.statements[0]
    assert "FROM ai_eval_case eval_case" in session.statements[2]
    assert "FROM ai_eval_run run" in session.statements[3]
    assert "FROM ai_eval_result result" in session.statements[5]
    assert session.params[0] == {"tenant_id": "00000000-0000-0000-0000-000000000101"}


def test_eval_create_run_generates_deterministic_results_and_audit() -> None:
    session = FakeSession(
        [
            FakeResult(scalar=True),
            FakeResult([_case_row()]),
            FakeResult(scalar="run-1"),
            FakeResult(),
            FakeResult(),
            FakeResult(
                [
                    _run_row(
                        summary={
                            "average_score": 1.0,
                            "runtime": "python_deterministic",
                        }
                    )
                ]
            ),
            FakeResult(
                [
                    _result_row(
                        metrics={
                            "score": 1.0,
                            "intent_accuracy": {
                                "passed": True,
                                "score": 1.0,
                                "reason": "python deterministic eval runtime accepted the case",
                            },
                            "runtime": "python_deterministic",
                        },
                    )
                ]
            ),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/evals/runs",
            json={"eval_dataset_id": "dataset-1", "config": {"mode": "smoke"}},
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["run"]["status"] == "succeeded"
    assert data["results"][0]["status"] == "passed"
    assert data["results"][0]["metrics"]["runtime"] == "python_deterministic"
    assert "SELECT EXISTS" in session.statements[0]
    assert "INSERT INTO ai_eval_run" in session.statements[2]
    assert "INSERT INTO ai_eval_result" in session.statements[3]
    assert "UPDATE ai_eval_run" in session.statements[4]
    assert "INSERT INTO sys_audit_log" in session.statements[7]
    assert session.params[2] is not None
    assert session.params[2]["config"] == '{"mode": "smoke"}'
    assert session.params[7] is not None
    assert session.params[7]["action"] == "ai.eval.run.create"


def test_eval_create_run_can_enqueue_sys_job_for_worker_runtime() -> None:
    session = FakeSession(
        [
            FakeResult(scalar=True),
            FakeResult([_case_row()]),
            FakeResult(scalar="run-queued"),
            FakeResult(
                [
                    {
                        "id": "job-1",
                        "tenant_id": "00000000-0000-0000-0000-000000000101",
                        "job_type": "eval_job",
                        "queue": "eval",
                        "status": "queued",
                        "retry_count": 0,
                        "max_retries": 3,
                        "locked_by": None,
                        "heartbeat_recorded": False,
                        "payload": {
                            "eval_run_id": "run-queued",
                            "eval_dataset_id": "dataset-1",
                            "eval_case_ids": ["case-1"],
                            "config": {"execution_mode": "queued"},
                        },
                    }
                ]
            ),
            FakeResult(
                [
                    _run_row(
                        run_id="run-queued",
                        status="queued",
                        summary={
                            "case_count": 1,
                            "config": {"execution_mode": "queued"},
                        },
                    )
                ]
            ),
            FakeResult([]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/evals/runs",
            json={
                "eval_dataset_id": "dataset-1",
                "config": {"execution_mode": "queued"},
            },
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["run"]["status"] == "queued"
    assert data["results"] == []
    assert "INSERT INTO ai_eval_run" in session.statements[2]
    assert "INSERT INTO sys_job" in session.statements[3]
    assert session.params[3] is not None
    assert session.params[3]["job_type"] == "eval_job"
    assert session.params[3]["queue"] == "eval"
    assert '"eval_run_id": "run-queued"' in str(session.params[3]["payload"])
    assert "INSERT INTO sys_audit_log" in session.statements[6]
    assert session.params[6] is not None
    assert session.params[6]["action"] == "ai.eval.run.enqueue"


def test_eval_invalid_and_not_found_errors_match_envelope() -> None:
    invalid_session = FakeSession([])
    invalid_app = _app_with_session(invalid_session)
    with TestClient(invalid_app) as test_client:
        invalid = test_client.post(
            "/api/admin/evals/datasets",
            json={"code": "Bad Code!", "name": "Regression"},
        )

    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "invalid_eval_request"
    assert invalid_session.statements == []

    missing_session = FakeSession([FakeResult([])])
    missing_app = _app_with_session(missing_session)
    with TestClient(missing_app) as test_client:
        missing = test_client.get("/api/admin/evals/runs/run-missing")

    assert missing.status_code == 404
    assert missing.json()["error"] == {
        "code": "eval_not_found",
        "message": "eval run was not found",
    }


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _dataset_row() -> dict[str, Any]:
    return {
        "id": "dataset-1",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "code": "training_smoke",
        "name": "Training Smoke",
        "description": "M5 eval smoke",
        "case_count": 20,
        "run_count": 1,
        "latest_run_status": "succeeded",
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }


def _case_row() -> dict[str, Any]:
    return {
        "id": "case-1",
        "eval_dataset_id": "dataset-1",
        "case_type": "intent",
        "input": {"input": "generate quiz"},
        "expected": {"intent": "quiz_generation"},
        "metadata": {"source": "test"},
        "review_status": "pending",
        "reviewed_by": None,
        "reviewed_at": None,
        "review_note": None,
        "created_at": "2026-06-27T00:00:00+00:00",
    }


def _run_row(
    summary: Optional[dict[str, Any]] = None,
    run_id: str = "run-1",
    status: str = "succeeded",
) -> dict[str, Any]:
    return {
        "id": run_id,
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "eval_dataset_id": "dataset-1",
        "dataset_code": "training_smoke",
        "status": status,
        "summary": summary or {"average_score": 1.0},
        "created_by": "00000000-0000-0000-0000-000000009001",
        "result_count": 1,
        "passed_count": 1,
        "failed_count": 0,
        "created_at": "2026-06-27T00:00:00+00:00",
        "finished_at": "2026-06-27T00:00:01+00:00",
    }


def _result_row(metrics: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    return {
        "id": "result-1",
        "eval_run_id": "run-1",
        "eval_case_id": "case-1",
        "case_type": "intent",
        "status": "passed",
        "metrics": metrics or {"score": 1.0},
        "output": {"predicted_intent": "quiz_generation"},
        "error_message": None,
        "created_at": "2026-06-27T00:00:00+00:00",
    }


def _trend_row() -> dict[str, Any]:
    return {
        "bucket_date": "2026-06-27",
        "run_count": 1,
        "average_score": 1.0,
        "passed_count": 1,
        "failed_count": 0,
    }
