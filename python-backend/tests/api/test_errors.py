from __future__ import annotations

from typing import Annotated, Optional

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from pivot.api.app import create_app
from pivot.api.context import TenantContext
from pivot.api.deps import require_any_permission
from pivot.api.errors import ApiError
from pivot.infrastructure.db import Database
from pivot.settings import Settings


def test_api_errors_use_contract_compatible_error_envelope() -> None:
    app: FastAPI = create_app(Settings(env="test", database_url=None))

    @app.get("/test/denied")
    async def denied() -> None:
        raise ApiError.permission_denied("permission_not_granted")

    with TestClient(app) as test_client:
        response = test_client.get("/test/denied")

    assert response.status_code == 403
    assert response.json() == {
        "error": {
            "code": "permission_denied",
            "message": "permission_not_granted",
        }
    }


def test_permission_placeholder_denies_unknown_roles() -> None:
    with TestClient(create_app(Settings(env="test", database_url=None))) as test_client:
        response = test_client.get(
            "/api/admin/production/readiness",
            headers={"x-pivot-role-codes": "viewer"},
        )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


def test_permission_dependency_uses_db_when_session_factory_exists() -> None:
    session = FakePermissionSession([FakePermissionResult(scalar=True)])
    app = create_app(Settings(env="test", database_url=None))
    app.state.database = FakePermissionDatabase(session)

    @app.get("/test/db-permission")
    async def db_permission(
        _context: Annotated[
            TenantContext,
            Depends(require_any_permission("ai:dashboard:view")),
        ],
    ) -> dict[str, str]:
        return {"status": "ok"}

    with TestClient(app) as test_client:
        response = test_client.get(
            "/test/db-permission",
            headers={"x-pivot-role-codes": "viewer"},
        )

    assert response.status_code == 200
    assert "FROM sys_tenant_user tenant_user" in session.statements[0]


def test_permission_dependency_db_denial_overrides_header_admin_fallback() -> None:
    app = create_app(Settings(env="test", database_url=None))
    app.state.database = FakePermissionDatabase(
        FakePermissionSession([FakePermissionResult(scalar=False)])
    )

    @app.get("/test/db-denied")
    async def db_denied(
        _context: Annotated[
            TenantContext,
            Depends(require_any_permission("ai:dashboard:view")),
        ],
    ) -> dict[str, str]:
        return {"status": "ok"}

    with TestClient(app) as test_client:
        response = test_client.get(
            "/test/db-denied",
            headers={"x-pivot-role-codes": "customer_admin"},
        )

    assert response.status_code == 403
    assert response.json()["error"]["message"] == "permission_not_granted"


class FakePermissionResult:
    def __init__(self, scalar: Optional[object] = None) -> None:
        self.scalar = scalar

    def scalar_one_or_none(self) -> Optional[object]:
        return self.scalar


class FakePermissionSession:
    def __init__(self, results: list[FakePermissionResult]) -> None:
        self.results = results
        self.statements: list[str] = []

    def begin(self) -> FakePermissionSession:
        return self

    async def __aenter__(self) -> FakePermissionSession:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def execute(
        self,
        statement: object,
        _params: object = None,
    ) -> FakePermissionResult:
        self.statements.append(str(statement))
        return self.results.pop(0)


class FakePermissionSessionFactory:
    def __init__(self, session: FakePermissionSession) -> None:
        self.session = session

    def __call__(self) -> FakePermissionSession:
        return self.session


class FakePermissionDatabase(Database):
    def __init__(self, session: FakePermissionSession) -> None:
        super().__init__(Settings(env="test", database_url=None))
        self.session_factory = FakePermissionSessionFactory(session)  # type: ignore[assignment]

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None
