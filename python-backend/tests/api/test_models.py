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


def test_models_read_routes_match_admin_typed_client_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_provider_row()]),
            FakeResult([_route_row()]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        providers = test_client.get("/api/admin/models/providers")
        routes = test_client.get("/api/admin/models/routes")

    assert providers.status_code == 200
    assert providers.json()["data"] == [_provider_row()]
    assert routes.status_code == 200
    assert routes.json()["data"][0]["task"] == "rag.answer"
    assert routes.json()["data"][0]["model_profile"] == "demo-chat-model"
    assert "FROM ai_model_provider provider" in session.statements[0]
    assert "FROM ai_model_route route" in session.statements[1]
    assert "route.tenant_id = CAST(:tenant_id AS uuid)" in session.statements[1]
    assert session.params[0] == {"tenant_id": "00000000-0000-0000-0000-000000000101"}
    assert session.params[1] == {"tenant_id": "00000000-0000-0000-0000-000000000101"}


def test_model_mock_call_resolves_route_records_usage_and_audit() -> None:
    session = FakeSession(
        [
            FakeResult([_resolved_profile_row()]),
            FakeResult(scalar="00000000-0000-0000-0000-000000002901"),
            FakeResult(),
            FakeResult([]),
            FakeResult([_rate_limit_policy_row()]),
            FakeResult([]),
            FakeResult([_quota_policy_row()]),
            FakeResult([_usage_row(metric="ai.tokens.input", amount=128)]),
            FakeResult([_usage_row(metric="ai.requests", amount=1)]),
            FakeResult(scalar=128),
            FakeResult(scalar=1),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post("/api/admin/models/mock-call")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["request"]["tenant"]["tenant_id"] == "00000000-0000-0000-0000-000000000101"
    assert data["request"]["kind"] == "Llm"
    assert data["request"]["input"]["Messages"][0]["role"] == "User"
    assert data["response"]["status"] == "Succeeded"
    assert data["response"]["output"] == {
        "Text": {"text": "Demo model response from routed profile."}
    }
    assert data["response"]["usage"] == {
        "input_units": 128,
        "output_units": 64,
        "estimated_cost": 0.0,
    }
    assert data["model_usage_id"] == "00000000-0000-0000-0000-000000002901"
    assert data["usage_hook"]["dimensions"] == [
        "tokens",
        "requests",
        "storage_bytes",
        "vector_rows",
        "tool_calls",
        "media_jobs",
    ]
    assert data["usage_hook"]["quota"]["used"] == 128
    assert data["usage_hook"]["rate_limit"]["used_in_window"] == 1
    assert "INSERT INTO ai_model_usage" in session.statements[1]
    assert "pg_advisory_xact_lock" in session.statements[2]
    assert "INSERT INTO sys_rate_limit_policy" in session.statements[4]
    assert "INSERT INTO sys_quota_policy" in session.statements[6]
    assert "INSERT INTO sys_usage_meter" in session.statements[7]
    assert "INSERT INTO sys_audit_log" in session.statements[11]
    assert session.params[0] is not None
    assert session.params[0]["task"] == "rag.answer"
    assert session.params[0]["model_kind"] == "llm"
    assert session.params[1] is not None
    assert session.params[1]["estimated_cost"] == 0.0
    assert session.params[11] is not None
    assert session.params[11]["action"] == "ai.model.mock_call"


def test_model_mock_call_returns_contract_not_found_envelope_for_missing_route() -> None:
    session = FakeSession([FakeResult([])])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post("/api/admin/models/mock-call")

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "model_route_not_found",
        "message": "model route was not found",
    }
    assert "INSERT INTO ai_model_usage" not in "\n".join(session.statements)


def test_route_preview_uses_contract_enum_serialization() -> None:
    app = create_app(Settings(env="test", database_url=None))

    with TestClient(app) as test_client:
        response = test_client.get("/api/ai/models/route-preview")

    assert response.status_code == 200
    assert response.json()["data"]["kind"] == "Llm"


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _provider_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000002001",
        "provider_type": "openai-compatible",
        "name": "Demo OpenAI Compatible Provider",
        "enabled": True,
    }


def _route_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000003001",
        "task": "rag.answer",
        "model_kind": "llm",
        "model_profile": "demo-chat-model",
        "priority": 100,
    }


def _resolved_profile_row() -> dict[str, Any]:
    return {
        "provider_type": "openai-compatible",
        "deployment_id": "00000000-0000-0000-0000-000000002002",
        "model_profile_id": "00000000-0000-0000-0000-000000002003",
        "model_name": "demo-chat-model",
        "model_kind": "llm",
        "cost_spec": {"unit": "token", "input_per_1k": 0, "output_per_1k": 0},
    }


def _rate_limit_policy_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000002911",
        "key_template": "tenant:00000000-0000-0000-0000-000000000101:ai.requests",
        "limit_value": 1000,
        "window_seconds": 60,
    }


def _quota_policy_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000002912",
        "metric": "ai.tokens.input",
        "limit_value": 1000000,
        "period": "day",
    }


def _usage_row(*, metric: str, amount: int) -> dict[str, Any]:
    return {
        "id": f"usage-{metric}",
        "metric": metric,
        "amount": amount,
    }
