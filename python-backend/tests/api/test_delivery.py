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


def test_delivery_read_routes_match_admin_typed_client_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_template_row()]),
            FakeResult([_apply_row()]),
            FakeResult([_smoke_row()]),
            FakeResult([_template_row()]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        templates = test_client.get("/api/admin/delivery/templates")
        applies = test_client.get("/api/admin/delivery/applies")
        smoke_runs = test_client.get("/api/admin/delivery/smoke-runs")
        validation = test_client.get(
            "/api/admin/delivery/templates/00000000-0000-0000-0000-000000026001/validate"
        )

    assert templates.status_code == 200
    assert templates.json()["data"][0]["code"] == "training-app"
    assert templates.json()["data"][0]["smoke_check_count"] == 2
    assert applies.status_code == 200
    assert applies.json()["data"][0]["plan"]["items"][0]["action"] == "upsert_role"
    assert smoke_runs.status_code == 200
    assert smoke_runs.json()["data"][0]["checks"][0]["name"] == "roles_exist"
    assert validation.status_code == 200
    assert validation.json()["data"]["capabilities"]["roles"] == 1
    assert "FROM ai_template template" in session.statements[0]
    assert "FROM ai_delivery_apply apply" in session.statements[1]
    assert "FROM ai_delivery_smoke_run smoke" in session.statements[2]
    assert session.params[1] == {"tenant_id": "00000000-0000-0000-0000-000000000101"}


def test_delivery_dry_run_creates_apply_evidence() -> None:
    session = FakeSession(
        [
            FakeResult([_template_row()]),
            FakeResult(scalar="00000000-0000-0000-0000-000000026101"),
            FakeResult(),
            FakeResult([_apply_row(status="succeeded")]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/delivery/templates/00000000-0000-0000-0000-000000026001/dry-run",
            json={"overrides": {}},
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["validation"]["valid"] is True
    assert data["apply"]["mode"] == "dry_run"
    assert data["apply"]["status"] == "succeeded"
    assert data["smoke"] is None
    assert "INSERT INTO ai_delivery_apply" in session.statements[1]
    assert "UPDATE ai_delivery_apply" in session.statements[2]
    assert session.params[1] is not None
    assert session.params[1]["mode"] == "dry_run"


def test_delivery_import_accepts_template_source_path() -> None:
    session = FakeSession([FakeResult([_template_row()]), FakeResult()])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/delivery/templates",
            json={"source_path": "customer-service-agent"},
        )

    assert response.status_code == 200
    assert "INSERT INTO ai_template" in session.statements[0]
    assert session.params[0] is not None
    assert session.params[0]["code"] == "customer-service-agent"
    manifest = session.params[0]["manifest"]
    assert isinstance(manifest, str)
    assert '"workspace": "apps/customer-service-agent"' in manifest


def test_delivery_apply_creates_resources_rollout_and_smoke_evidence() -> None:
    session = FakeSession(
        [
            FakeResult([_template_row()]),
            FakeResult(scalar="00000000-0000-0000-0000-000000026101"),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult(scalar="00000000-0000-0000-0000-000000006101"),
            FakeResult(scalar="00000000-0000-0000-0000-000000004001"),
            FakeResult(scalar="00000000-0000-0000-0000-000000014012"),
            FakeResult(),
            FakeResult(scalar="00000000-0000-0000-0000-000000037101"),
            FakeResult(),
            FakeResult(),
            FakeResult(scalar=1),
            FakeResult(scalar=1),
            FakeResult(scalar="00000000-0000-0000-0000-000000026201"),
            FakeResult([_smoke_row(apply_id="00000000-0000-0000-0000-000000026101")]),
            FakeResult(
                [
                    _apply_row(
                        mode="apply",
                        status="succeeded",
                        result={
                            "roles": 1,
                            "datasets": 1,
                            "apps": 1,
                            "rollout_evidence": 1,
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
            "/api/admin/delivery/templates/00000000-0000-0000-0000-000000026001/apply",
            json={"overrides": {}},
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["apply"]["mode"] == "apply"
    assert data["apply"]["status"] == "succeeded"
    assert data["apply"]["result"]["rollout_evidence"] == 1
    assert data["smoke"]["status"] == "succeeded"
    assert data["smoke"]["apply_id"] == "00000000-0000-0000-0000-000000026101"
    assert any("UPDATE sys_tenant" in statement for statement in session.statements)
    assert any("INSERT INTO sys_tenant_role" in statement for statement in session.statements)
    assert any("INSERT INTO ai_dataset" in statement for statement in session.statements)
    assert any("INSERT INTO ai_app_release" in statement for statement in session.statements)
    assert any("INSERT INTO ai_rollout_event" in statement for statement in session.statements)
    assert any("INSERT INTO ai_delivery_smoke_run" in statement for statement in session.statements)
    assert any("INSERT INTO sys_audit_log" in statement for statement in session.statements)


def test_delivery_dry_run_smoke_persists_successful_checks() -> None:
    session = FakeSession(
        [
            FakeResult([_template_row()]),
            FakeResult(scalar="00000000-0000-0000-0000-000000026201"),
            FakeResult([_smoke_row(status="succeeded")]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/delivery/smoke-runs",
            json={
                "template_id": "00000000-0000-0000-0000-000000026001",
                "apply_id": None,
                "dry_run": True,
            },
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "succeeded"
    assert data["summary"] == {"passed": 2, "failed": 0, "total": 2}
    assert all(check["ok"] for check in data["checks"])
    assert "INSERT INTO ai_delivery_smoke_run" in session.statements[1]
    assert session.params[1] is not None
    assert '"failed": 0' in str(session.params[1]["summary"])


def test_delivery_not_found_keeps_error_envelope() -> None:
    session = FakeSession([FakeResult([])])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get(
            "/api/admin/delivery/templates/00000000-0000-0000-0000-000000026099/validate"
        )

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "delivery_not_found",
        "message": "template was not found",
    }


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_transaction
    return app


def _template_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000026001",
        "code": "training-app",
        "name": "Training App",
        "version": "0.1.0",
        "category": "training",
        "role_count": 1,
        "app_count": 1,
        "smoke_check_count": 2,
        "manifest": _manifest(),
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }


def _apply_row(
    *,
    mode: str = "dry_run",
    status: str = "running",
    result: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000026101",
        "template_id": "00000000-0000-0000-0000-000000026001",
        "template_code": "training-app",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "mode": mode,
        "status": status,
        "plan": {"items": [{"action": "upsert_role"}]},
        "result": result or {"dry_run": True, "applied": False},
        "manual_steps": [],
        "applied_by": "00000000-0000-0000-0000-000000009001",
        "created_at": "2026-06-27T00:00:00+00:00",
        "finished_at": "2026-06-27T00:00:01+00:00",
    }


def _smoke_row(
    *,
    status: str = "succeeded",
    apply_id: Optional[str] = None,
) -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000026201",
        "template_id": "00000000-0000-0000-0000-000000026001",
        "template_code": "training-app",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "apply_id": apply_id,
        "status": status,
        "checks": [
            {"name": "roles_exist", "ok": True, "detail": "would check 1 expected resources"},
            {
                "name": "app_entry_available",
                "ok": True,
                "detail": "would check 1 expected resources",
            },
        ],
        "summary": {"passed": 2, "failed": 0, "total": 2},
        "created_by": "00000000-0000-0000-0000-000000009001",
        "created_at": "2026-06-27T00:00:00+00:00",
    }


def _manifest() -> dict[str, Any]:
    return {
        "schema_version": "delivery.template.v1",
        "category": "training",
        "roles": [{"code": "training_manager", "permissions": ["ai:training:manage"]}],
        "apps": [{"code": "training"}],
        "datasets": [{"code": "training_default"}],
        "model_routes": [{"task": "rag_answer", "model_kind": "chat"}],
        "smoke_checks": ["roles_exist", "frontend_entry_available"],
    }
