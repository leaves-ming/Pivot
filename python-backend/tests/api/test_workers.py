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


def test_parser_worker_claim_matches_sidecar_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_sys_job_row()]),
            FakeResult([_parse_job_row()]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/workers/parser/jobs/claim",
            json={"worker_id": "parser-1", "queue": "default", "job_type": "parser_job"},
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["id"] == "job-1"
    assert data["tenant_id"] == "tenant-1"
    assert data["document_id"] == "document-1"
    assert data["input_asset"]["storage_uri"] == "file:///tmp/document.md"
    assert data["parser_type"] == "markdown"
    assert "UPDATE sys_job" in session.statements[0]
    assert "FROM ai_parse_job parse_job" in session.statements[1]
    assert session.params[0] is not None
    assert session.params[0]["worker_id"] == "parser-1"


def test_parser_worker_heartbeat_upload_and_fail_update_state() -> None:
    session = FakeSession(
        [
            FakeResult([_sys_job_row()]),
            FakeResult([_sys_job_row()]),
            FakeResult([_parse_job_row()]),
            FakeResult(scalar="asset-out"),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult([_chunk_row()]),
            FakeResult([_embedding_route_row()]),
            FakeResult([_vector_collection_row()]),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult([_sys_job_row(retry_count=2, max_retries=3)]),
            FakeResult(),
            FakeResult(),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        heartbeat = test_client.post(
            "/api/workers/parser/jobs/job-1/heartbeat",
            json={"worker_id": "parser-1"},
        )
        upload = test_client.post(
            "/api/workers/parser/jobs/job-1/result",
            json={
                "worker_id": "parser-1",
                "result": {
                    "status": "succeeded",
                    "parser_type": "markdown",
                    "source_uri": "file:///tmp/document.md",
                    "tenant_id": "tenant-1",
                    "document_id": "document-1",
                    "text": "Parsed text",
                    "blocks": [{"index": 0, "text": "Parsed text"}],
                },
            },
        )
        failed = test_client.post(
            "/api/workers/parser/jobs/job-1/fail",
            json={
                "worker_id": "parser-1",
                "error_message": "parser crashed",
                "retryable": False,
            },
        )

    assert heartbeat.status_code == 200
    assert heartbeat.json()["data"] == {
        "job_id": "job-1",
        "parse_job_id": "parse-job-1",
        "status": "running",
        "output_asset_id": None,
    }
    assert upload.status_code == 200
    assert upload.json()["data"]["status"] == "succeeded"
    assert upload.json()["data"]["output_asset_id"] == "asset-out"
    assert failed.status_code == 200
    assert failed.json()["data"]["status"] == "dead_letter"
    assert "INSERT INTO ai_document_asset" in session.statements[3]
    assert "UPDATE ai_parse_job" in session.statements[4]
    assert "UPDATE ai_document" in session.statements[5]
    assert "DELETE FROM ai_chunk" in session.statements[6]
    assert "INSERT INTO ai_chunk" in session.statements[7]
    assert "SELECT" in session.statements[8]
    assert "rag.embedding" in session.statements[8]
    assert "INSERT INTO ai_embedding" in session.statements[10]
    assert "knowledge_ingest" in str(session.params[11])
    assert "UPDATE sys_job" in session.statements[12]
    assert "knowledge_ingest" in str(session.params[12])
    assert "INSERT INTO sys_job_dead_letter" in session.statements[16]


def test_parser_worker_retryable_fail_requeues_without_dead_letter() -> None:
    session = FakeSession(
        [
            FakeResult([_sys_job_row(retry_count=0, max_retries=3)]),
            FakeResult(),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        failed = test_client.post(
            "/api/workers/parser/jobs/job-1/fail",
            json={
                "worker_id": "parser-1",
                "error_message": "temporary parser error",
                "retryable": True,
            },
        )

    assert failed.status_code == 200
    assert failed.json()["data"]["status"] == "queued"
    assert "UPDATE ai_parse_job" in session.statements[1]
    assert "UPDATE sys_job" in session.statements[2]
    assert len(session.statements) == 3
    assert session.params[2] is not None
    assert session.params[2]["status"] == "queued"


def test_parser_worker_rejects_mismatched_result_scope_and_invalid_token() -> None:
    token_app = create_app(
        Settings(env="test", database_url=None, parser_callback_token="secret-token")
    )
    with TestClient(token_app) as test_client:
        unauthorized = test_client.post(
            "/api/workers/parser/jobs/claim",
            json={"worker_id": "parser-1"},
        )

    assert unauthorized.status_code == 403
    assert unauthorized.json()["error"]["code"] == "permission_denied"

    session = FakeSession([FakeResult([_sys_job_row()]), FakeResult([_parse_job_row()])])
    app = _app_with_session(session)
    with TestClient(app) as test_client:
        invalid_scope = test_client.post(
            "/api/workers/parser/jobs/job-1/result",
            json={
                "worker_id": "parser-1",
                "result": {
                    "status": "succeeded",
                    "parser_type": "markdown",
                    "source_uri": "file:///tmp/document.md",
                    "tenant_id": "other-tenant",
                    "document_id": "document-1",
                },
            },
        )

    assert invalid_scope.status_code == 400
    assert invalid_scope.json()["error"]["code"] == "invalid_parser_job"


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _sys_job_row(retry_count: int = 0, max_retries: int = 3) -> dict[str, Any]:
    return {
        "id": "job-1",
        "tenant_id": "tenant-1",
        "retry_count": retry_count,
        "max_retries": max_retries,
        "payload": {
            "parse_job_id": "parse-job-1",
            "input_asset": {
                "id": "asset-in",
                "storage_uri": "file:///tmp/document.md",
                "mime_type": "text/markdown",
                "filename": "document.md",
                "size_bytes": 128,
            },
        },
    }


def _parse_job_row() -> dict[str, Any]:
    return {
        "id": "parse-job-1",
        "tenant_id": "tenant-1",
        "document_id": "document-1",
        "parser_type": "markdown",
    }


def _chunk_row() -> dict[str, Any]:
    return {
        "id": "chunk-1",
        "dataset_id": "dataset-1",
        "document_id": "document-1",
        "chunk_index": 0,
        "token_count": 2,
        "page_no": None,
        "section_path": None,
        "hash": "chunk-hash",
    }


def _embedding_route_row() -> dict[str, Any]:
    return {
        "provider_type": "mock",
        "deployment_id": "deployment-1",
        "model_profile_id": "profile-embedding-1",
        "model_name": "demo-embedding-model",
        "embedding_spec": {
            "dimension": 1024,
            "normalize": True,
            "distance_metric": "cosine",
        },
    }


def _vector_collection_row() -> dict[str, Any]:
    return {
        "id": "collection-1",
        "collection_name": "demo_training_bge_1024_cosine",
        "dimension": 1024,
        "metric_type": "cosine",
    }
