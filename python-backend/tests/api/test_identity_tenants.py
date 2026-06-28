from __future__ import annotations

import json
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


def test_admin_tenants_route_uses_repository_shape() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "tenant-1",
                        "code": "demo",
                        "name": "Demo Tenant",
                        "status": "active",
                    }
                ]
            )
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/tenants")

    assert response.status_code == 200
    assert response.json()["data"] == [
        {"id": "tenant-1", "code": "demo", "name": "Demo Tenant", "status": "active"}
    ]
    assert "FROM sys_tenant" in session.statements[0]


def test_github_account_read_and_unlink_keep_contract_envelope() -> None:
    session = FakeSession(
        [
            FakeResult([_account_row()]),
            FakeResult(scalar="account-1"),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        account_response = test_client.get("/api/auth/github/account")
        unlink_response = test_client.delete("/api/auth/github/account")

    assert account_response.status_code == 200
    account = account_response.json()["data"]
    assert account["id"] == "account-1"
    assert account["metadata"]["login"] == "pivot-demo"

    assert unlink_response.status_code == 200
    assert unlink_response.json()["data"] == {
        "removed": True,
        "external_account_id": "account-1",
    }
    assert "DELETE FROM sys_external_account account" in session.statements[1]
    assert "INSERT INTO sys_audit_log" in session.statements[2]


def test_identity_mock_route_returns_provider_state_and_account() -> None:
    session = FakeSession(
        [
            FakeResult(),
            FakeResult([_provider_row()]),
            FakeResult([{"state_id": "state-1", "expires_at": "2026-06-26T00:05:00+00:00"}]),
            FakeResult(scalar="state-1"),
            FakeResult([_account_row()]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post("/api/admin/identity/mock")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["provider"]["provider_type"] == "github"
    assert data["oauth_state"]["state_id"] == "state-1"
    assert data["oauth_state"]["consumed"] is True
    assert data["oauth_state"]["state_hash_preview"].endswith("...")
    assert data["external_account"]["external_subject"] == "github:pivot-demo-user"
    assert "INSERT INTO sys_identity_provider" in session.statements[1]
    assert "INSERT INTO sys_oauth_state" in session.statements[2]
    assert "UPDATE sys_oauth_state" in session.statements[3]
    assert "INSERT INTO sys_external_account" in session.statements[4]


def test_github_login_route_returns_dev_oauth_contract() -> None:
    session = FakeSession(
        [
            FakeResult([_provider_row()]),
            FakeResult([{"state_id": "state-1", "expires_at": "2026-06-26T00:05:00+00:00"}]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/auth/github/login")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["provider"]["id"] == "provider-1"
    assert data["state_id"] == "state-1"
    assert data["state"]
    assert data["requested_scopes"] == ["read:user", "user:email"]
    assert data["repo_access_granted"] is False
    assert "scope=read%3Auser%20user%3Aemail" in data["authorization_url"]
    assert "repo" not in data["authorization_url"]
    assert "/api/auth/github/callback?code=pivot-demo-code&state=" in data["dev_callback_url"]
    assert "INSERT INTO sys_oauth_state" in session.statements[1]
    assert "INSERT INTO sys_audit_log" in session.statements[2]


def test_github_callback_consumes_state_and_binds_external_account() -> None:
    session = FakeSession(
        [
            FakeResult([_consumed_state_row()]),
            FakeResult([_provider_row()]),
            FakeResult([_account_row(metadata={"login": "pivot-demo-callback"})]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/auth/github/callback?code=demo-code&state=demo-state")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["provider"]["provider_type"] == "github"
    assert data["external_account"]["id"] == "account-1"
    assert data["github_login"].startswith("pivot-demo-")
    assert data["email"] == "admin@pivot.local"
    assert data["repo_access_granted"] is False
    assert "UPDATE sys_oauth_state state" in session.statements[0]
    assert "INSERT INTO sys_external_account" in session.statements[2]
    assert session.params[2] is not None
    metadata = json.loads(str(session.params[2]["metadata"]))
    assert metadata["repo_access_granted"] is False
    assert metadata["repo_permission_source"] == "not_requested"


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _provider_row() -> dict[str, object]:
    return {
        "id": "provider-1",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "provider_type": "github",
        "name": "GitHub Demo OAuth",
        "client_id": "pivot-github-client-dev",
        "allowed_domains": ["pivot.local"],
        "enabled": True,
    }


def _consumed_state_row() -> dict[str, object]:
    return {
        "provider_id": "provider-1",
        "allowed_domains": ["pivot.local"],
        "tenant_policy": {"require_verified_email": True},
    }


def _account_row(metadata: Optional[dict[str, object]] = None) -> dict[str, object]:
    return {
        "id": "account-1",
        "provider_id": "provider-1",
        "external_subject": "github:pivot-demo-user",
        "user_id": "00000000-0000-0000-0000-000000009001",
        "metadata": metadata or {"login": "pivot-demo", "source": "mock"},
        "last_login_recorded": True,
    }
