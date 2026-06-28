from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any, Mapping, Optional, cast

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.app import create_app
from pivot.api.deps import request_transaction
from pivot.settings import Settings

TENANT_ID = "00000000-0000-0000-0000-000000000101"
USER_ID = "00000000-0000-0000-0000-000000009001"
APP_ID = "00000000-0000-0000-0000-000000004001"
DATASET_ID = "00000000-0000-0000-0000-000000006101"
TASK_ID = "00000000-0000-0000-0000-000000014101"
QUIZ_ID = "00000000-0000-0000-0000-000000014201"
QUESTION_ID = "00000000-0000-0000-0000-000000014211"


class FakeResult:
    def __init__(
        self,
        rows: Optional[list[Any]] = None,
        scalar: Optional[object] = None,
    ) -> None:
        self.rows = rows or []
        self.scalar = scalar

    def mappings(self) -> FakeResult:
        return self

    def all(self) -> list[Any]:
        return self.rows

    def first(self) -> Optional[Any]:
        return self.rows[0] if self.rows else None

    def one(self) -> Any:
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


def test_admin_training_read_routes_match_apps_page_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_app_row()]),
            FakeResult([_task_row()]),
            FakeResult([_tenant_record_row()]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        apps = test_client.get("/api/admin/apps")
        tasks = test_client.get("/api/admin/training/tasks")
        records = test_client.get("/api/admin/training/records")

    assert apps.status_code == 200
    assert apps.json()["data"][0]["app_type"] == "training"
    assert tasks.status_code == 200
    assert tasks.json()["data"][0]["progress"]["status"] == "not_started"
    assert records.status_code == 200
    assert records.json()["data"][0]["weak_points"] == ["security policy"]
    assert "FROM ai_app app" in session.statements[0]
    assert "FROM training_task task" in session.statements[1]
    assert "FROM sys_tenant_user tenant_user" in session.statements[2]
    assert session.params[0] == {"tenant_id": TENANT_ID}


def test_admin_app_create_and_publish_keep_api_shape_and_audit() -> None:
    session = FakeSession(
        [
            FakeResult(scalar=APP_ID),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult([_app_row()]),
            FakeResult(),
            FakeResult([_release_row()]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        created = test_client.post(
            "/api/admin/apps",
            json={
                "code": "training-demo",
                "name": "Training Demo",
                "app_type": "training",
                "brand_config": {"name": "Training Demo"},
                "default_config": {"entry_url": "http://localhost:3002"},
                "visibility": "tenant",
                "default_dataset_id": DATASET_ID,
                "visible_role_codes": ["employee"],
            },
        )
        published = test_client.post(
            f"/api/admin/apps/{APP_ID}/publish",
            json={"version": "0.2.0"},
        )

    assert created.status_code == 200
    assert created.json()["data"]["default_dataset_id"] == DATASET_ID
    assert published.status_code == 200
    assert published.json()["data"]["version"] == "0.2.0"
    assert "INSERT INTO ai_app" in session.statements[0]
    assert "INSERT INTO ai_app_dataset_binding" in session.statements[1]
    assert "INSERT INTO ai_app_visible_role" in session.statements[2]
    assert "INSERT INTO ai_app_release" in session.statements[3]
    assert "INSERT INTO sys_audit_log" in session.statements[5]
    assert "WITH snapshot AS" in session.statements[6]
    assert "INSERT INTO sys_audit_log" in session.statements[7]
    assert session.params[0] is not None
    assert session.params[0]["tenant_id"] == TENANT_ID
    assert session.params[5] is not None
    assert session.params[5]["action"] == "ai.app.create"
    assert session.params[7] is not None
    assert session.params[7]["action"] == "ai.app.publish"


def test_admin_training_task_create_with_quiz_and_publish_are_repository_backed() -> None:
    session = FakeSession(
        [
            FakeResult(scalar=True),
            FakeResult(scalar=TASK_ID),
            FakeResult(),
            FakeResult(),
            FakeResult(scalar=QUIZ_ID),
            FakeResult(),
            FakeResult([_task_row(material_count=1, quiz_count=1, status="published")]),
            FakeResult([_material_row()]),
            FakeResult([_quiz_row()]),
            FakeResult([_question_row()]),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult(scalar=TASK_ID),
            FakeResult([_task_row(status="published")]),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        created = test_client.post(
            "/api/admin/training/tasks",
            json={
                "app_id": APP_ID,
                "title": "Policy Readiness",
                "description": "Read and pass the quiz.",
                "dataset_ids": [DATASET_ID],
                "visible_role_codes": ["employee"],
                "publish": True,
                "quiz": {
                    "title": "Policy Quiz",
                    "passing_score": 66,
                    "max_attempts": 3,
                    "questions": [
                        {
                            "question_type": "single_choice",
                            "prompt": "Which action is required before planned leave?",
                            "options": [{"id": "b", "text": "Submit approval"}],
                            "correct_answer": ["b"],
                            "citation_refs": [{"label": "leave policy"}],
                            "weak_point": "leave policy",
                            "points": 1,
                        }
                    ],
                },
            },
        )
        published = test_client.post(f"/api/admin/training/tasks/{TASK_ID}/publish")

    assert created.status_code == 200
    assert created.json()["data"]["task"]["status"] == "published"
    assert created.json()["data"]["quiz"]["questions"][0]["id"] == QUESTION_ID
    assert published.status_code == 200
    assert published.json()["data"]["task"]["id"] == TASK_ID
    assert "SELECT EXISTS" in session.statements[0]
    assert "INSERT INTO training_task" in session.statements[1]
    assert "INSERT INTO training_task_material" in session.statements[2]
    assert "INSERT INTO training_task_visible_role" in session.statements[3]
    assert "INSERT INTO training_quiz" in session.statements[4]
    assert "INSERT INTO training_quiz_question" in session.statements[5]
    assert "INSERT INTO sys_audit_log" in session.statements[12]
    assert "UPDATE training_task" in session.statements[13]
    assert "INSERT INTO sys_audit_log" in session.statements[18]
    assert session.params[12] is not None
    assert session.params[12]["action"] == "training.task.create"
    assert session.params[18] is not None
    assert session.params[18]["action"] == "training.task.publish"


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _app_row() -> dict[str, Any]:
    return {
        "id": APP_ID,
        "tenant_id": TENANT_ID,
        "code": "training-demo",
        "name": "Training Demo",
        "app_type": "training",
        "status": "active",
        "brand_config": {"name": "Training Demo"},
        "default_config": {
            "entry_url": "http://localhost:3002",
            "default_dataset_id": DATASET_ID,
        },
        "visibility": "tenant",
        "entry_url": "http://localhost:3002",
        "default_dataset_id": DATASET_ID,
        "published_version": "0.2.0",
        "draft_version": "0.2.0-draft",
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }


def _release_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000014012",
        "app_id": APP_ID,
        "version": "0.2.0",
        "status": "published",
        "config_snapshot": {"app_type": "training"},
        "published_at": "2026-06-27T00:00:00+00:00",
        "created_at": "2026-06-27T00:00:00+00:00",
    }


def _task_row(
    *,
    material_count: int = 0,
    quiz_count: int = 0,
    status: str = "published",
) -> dict[str, Any]:
    return {
        "id": TASK_ID,
        "app_id": APP_ID,
        "title": "Policy Readiness",
        "description": "Read and pass the quiz.",
        "status": status,
        "due_at": None,
        "visibility": "private",
        "material_count": material_count,
        "quiz_count": quiz_count,
        "progress_status": None,
        "progress_percent": None,
        "qa_count": None,
        "citation_click_count": None,
        "quiz_attempt_count": None,
        "started_at": None,
        "completed_at": None,
        "last_activity_at": None,
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }


def _material_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000014111",
        "dataset_id": DATASET_ID,
        "dataset_name": "Demo Training Dataset",
        "title": "Demo Training Dataset",
        "sort_order": 0,
    }


def _quiz_row() -> dict[str, Any]:
    return {
        "id": QUIZ_ID,
        "task_id": TASK_ID,
        "title": "Policy Quiz",
        "description": "Readiness check",
        "status": "published",
        "passing_score": 66,
        "max_attempts": 3,
        "question_count": 1,
        "published_at": "2026-06-27T00:00:00+00:00",
    }


def _question_row() -> dict[str, Any]:
    return {
        "id": QUESTION_ID,
        "question_type": "single_choice",
        "prompt": "Which action is required before planned leave?",
        "options": [{"id": "b", "text": "Submit approval"}],
        "correct_answer": ["b"],
        "explanation": "Use the approval process.",
        "citation_refs": [{"label": "leave policy"}],
        "weak_point": "leave policy",
        "sort_order": 1,
        "points": 1,
    }


def _tenant_record_row() -> dict[str, Any]:
    return {
        "user_id": USER_ID,
        "display_name": "Demo Admin",
        "assigned_count": 1,
        "completed_count": 0,
        "average_progress": 25,
        "qa_count": 2,
        "quiz_attempt_count": 1,
        "passed_quiz_count": 0,
        "weak_points": ["security policy"],
    }
