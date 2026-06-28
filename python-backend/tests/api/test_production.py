from __future__ import annotations

from fastapi.testclient import TestClient

from pivot.api.app import create_app
from pivot.settings import Settings


def test_metrics_endpoint_returns_prometheus_text() -> None:
    app = create_app(Settings(env="test", database_url=None, metrics_enabled=True))
    with TestClient(app) as test_client:
        response = test_client.get("/metrics?tenant_id=tenant-a")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert 'pivot_ai_runs_total{tenant_id="tenant-a"} 0' in response.text
    assert "pivot_python_backend_info" in response.text
    assert 'pivot_agent_worker_enabled{backend="postgres",queue="agent"}' in response.text
    assert "pivot_agent_worker_iterations_total" in response.text
    assert 'pivot_eval_worker_enabled{backend="postgres",queue="eval"}' in response.text
    assert "pivot_eval_worker_iterations_total" in response.text


def test_metrics_endpoint_can_be_disabled() -> None:
    app = create_app(Settings(env="test", database_url=None, metrics_enabled=False))
    with TestClient(app) as test_client:
        response = test_client.get("/metrics")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


def test_production_readiness_keeps_frontend_shape() -> None:
    app = create_app(Settings(env="test", database_url=None))
    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/production/readiness")

    data = response.json()["data"]
    assert response.status_code == 200
    assert data["environment"] == "test"
    assert isinstance(data["checks"], list)
    assert {check["name"] for check in data["checks"]} >= {"database_ready", "schema_ready"}
    for key in [
        "security_policies",
        "observability_rules",
        "backup_policies",
        "restore_drills",
        "soak_runs",
        "model_circuit_breakers",
        "model_ops_alerts",
        "alert_deliveries",
        "rollout_policies",
        "retention_policies",
        "deployment_profiles",
        "performance_baselines",
    ]:
        assert key in data


def test_production_config_export_keeps_frontend_shape() -> None:
    app = create_app(Settings(env="test", database_url=None))
    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/production/config-export")

    data = response.json()["data"]
    assert response.status_code == 200
    assert data["http_addr"] == "127.0.0.1:62611"
    assert data["queue_runtime"]["backend"] == "postgres"
    assert data["agent_worker_runtime"]["queue"] == "ai_agent_run_queue"
    assert data["readiness_status"] in {"ready", "warning", "blocked"}
