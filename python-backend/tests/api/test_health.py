from __future__ import annotations

from fastapi.testclient import TestClient

from pivot.api.app import create_app
from pivot.api.context import DEFAULT_TENANT_ID, DEFAULT_USER_ID, TENANT_HEADER, USER_HEADER
from pivot.settings import Settings


def client() -> TestClient:
    app = create_app(Settings(env="test", database_url=None, metrics_enabled=True))
    return TestClient(app)


def test_health_uses_api_envelope_and_request_id() -> None:
    with client() as test_client:
        response = test_client.get("/health", headers={"x-request-id": "req-contract"})

    assert response.status_code == 200
    assert response.headers["x-request-id"] == "req-contract"
    assert response.json() == {
        "data": {
            "status": "ok",
            "service": "pivot-backend",
            "version": "0.1.0",
            "env": "test",
            "database": "not_configured",
        }
    }


def test_request_id_is_generated_when_missing() -> None:
    with client() as test_client:
        response = test_client.get("/health")

    assert response.status_code == 200
    assert response.headers["x-request-id"].startswith("req-")


def test_context_defaults_match_development_headers() -> None:
    with client() as test_client:
        response = test_client.get("/api/context")

    assert response.status_code == 200
    assert response.json()["data"] == {
        "tenant_id": DEFAULT_TENANT_ID,
        "user_id": DEFAULT_USER_ID,
        "role_codes": ["customer_admin"],
        "tenant_header": TENANT_HEADER,
        "user_header": USER_HEADER,
    }


def test_context_parses_tenant_user_and_roles() -> None:
    with client() as test_client:
        response = test_client.get(
            "/api/context",
            headers={
                "x-pivot-tenant-id": "tenant-a",
                "x-pivot-user-id": "user-a",
                "x-pivot-role-codes": "platform_admin, ai:dashboard:view",
            },
        )

    assert response.status_code == 200
    assert response.json()["data"]["tenant_id"] == "tenant-a"
    assert response.json()["data"]["user_id"] == "user-a"
    assert response.json()["data"]["role_codes"] == ["platform_admin", "ai:dashboard:view"]


def test_system_health_exposes_readiness_components() -> None:
    with client() as test_client:
        response = test_client.get("/api/system/health")

    data = response.json()["data"]
    assert response.status_code == 200
    assert data["service"] == "pivot-backend"
    assert data["database"] == "not_configured"
    assert data["status"] == "degraded"
    assert data["worker"] == "enabled"
    assert data["provider"] == "configured"
    assert data["rabbitmq"] == "optional"
    assert {component["name"] for component in data["components"]} >= {
        "database",
        "schema",
        "worker",
        "agent_worker_runtime",
        "eval_worker_runtime",
        "provider",
        "rabbitmq",
        "otel",
    }

    schema = next(component for component in data["components"] if component["name"] == "schema")
    assert schema["status"] == "not_configured"
    assert schema["metadata"]["checked_table_count"] > 0
    agent_worker = next(
        component for component in data["components"] if component["name"] == "agent_worker_runtime"
    )
    assert agent_worker["status"] in {"ready", "disabled"}
    assert "iterations_total" in agent_worker["metadata"]
    eval_worker = next(
        component for component in data["components"] if component["name"] == "eval_worker_runtime"
    )
    assert eval_worker["status"] in {"ready", "disabled"}
    assert "iterations_total" in eval_worker["metadata"]


def test_cors_preflight_returns_compat_headers() -> None:
    with client() as test_client:
        response = test_client.options("/health")

    assert response.status_code == 204
    assert response.headers["access-control-allow-origin"] == "*"
    assert "x-pivot-tenant-id" in response.headers["access-control-allow-headers"]
