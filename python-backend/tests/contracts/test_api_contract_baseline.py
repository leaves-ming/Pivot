from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from fastapi.testclient import TestClient

from pivot.api.app import create_app
from pivot.settings import Settings

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "api_contract_baseline.json"


def test_python_foundation_route_shapes_match_contract_fixture() -> None:
    fixture = _fixture()
    app = create_app(Settings(env="test", database_url=None, metrics_enabled=True))

    with TestClient(app) as client:
        for route in fixture["python_foundation_routes"]:
            response = client.request(route["method"], route["path"])
            assert response.status_code == 200, route["path"]
            assert _shape(response.json()) == route["expected_shape"]


def test_error_envelope_shape_matches_contract_fixture() -> None:
    fixture = _fixture()
    app = create_app(Settings(env="test", database_url=None, metrics_enabled=True))

    with TestClient(app) as client:
        response = client.get(
            "/api/admin/production/readiness",
            headers={"x-pivot-role-codes": "viewer"},
        )

    body = response.json()
    assert response.status_code == 403
    assert sorted(body.keys()) == sorted(fixture["envelopes"]["error"]["required_keys"])
    assert sorted(body["error"].keys()) == sorted(
        fixture["envelopes"]["error"]["error_required_keys"]
    )


def test_python_implemented_routes_are_registered() -> None:
    fixture = _fixture()
    app = create_app(Settings(env="test", database_url=None, metrics_enabled=True))
    implemented = _openapi_routes(app.openapi()["paths"])

    for route in fixture["python_foundation_routes"]:
        assert (route["method"], route["path"]) in implemented


def test_frontend_route_coverage_paths_exist_in_python_openapi() -> None:
    fixture = _fixture()
    app = create_app(Settings(env="test", database_url=None, metrics_enabled=True))
    python_paths = set(app.openapi()["paths"].keys())
    missing = [
        route for route in fixture["frontend_route_coverage"] if route["path"] not in python_paths
    ]

    assert missing == []


def test_contract_fixture_records_shared_headers() -> None:
    headers = _fixture()["headers"]

    assert headers == {
        "request_id": "x-request-id",
        "tenant": "x-pivot-tenant-id",
        "user": "x-pivot-user-id",
        "roles": "x-pivot-role-codes",
    }


def _fixture() -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(FIXTURE.read_text(encoding="utf-8")))


def _openapi_routes(paths: dict[str, Any]) -> set[tuple[str, str]]:
    routes: set[tuple[str, str]] = set()
    for path, operations in paths.items():
        for method in operations:
            routes.add((method.upper(), path))
    return routes


def _shape(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _shape(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return "array"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, str):
        return "str"
    if isinstance(value, (int, float)):
        return "number"
    if value is None:
        return "null"
    return type(value).__name__
