from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any, Mapping, Optional, cast

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.app import create_app
from pivot.api.deps import request_transaction
from pivot.settings import Settings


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


def test_admin_knowledge_datasets_keeps_api_shape() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "00000000-0000-0000-0000-000000006101",
                        "tenant_id": "00000000-0000-0000-0000-000000000101",
                        "name": "Policies",
                        "description": "Internal docs",
                        "status": "active",
                        "visibility": "tenant",
                        "document_count": 2,
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-01-02T00:00:00Z",
                    }
                ]
            )
        ]
    )
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/knowledge/datasets")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data == [
        {
            "id": "00000000-0000-0000-0000-000000006101",
            "name": "Policies",
            "description": "Internal docs",
            "status": "active",
            "visibility": "tenant",
            "document_count": 2,
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-02T00:00:00Z",
        }
    ]
    assert "FROM ai_dataset dataset" in session.statements[0]
    assert session.params[0] is not None
    assert session.params[0]["tenant_id"] == "00000000-0000-0000-0000-000000000101"


def test_admin_knowledge_vector_collections_exposes_not_configured_milvus_status() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "00000000-0000-0000-0000-000000006201",
                        "collection_name": "pivot_demo",
                        "model_profile_id": "00000000-0000-0000-0000-000000002001",
                        "model_name": "text-embedding",
                        "dimension": 1536,
                        "metric_type": "COSINE",
                        "index_type": "HNSW",
                        "status": "active",
                        "metadata": {"purpose": "rag"},
                        "embedding_count": 12,
                        "last_embedding_at": "2026-01-02T00:00:00Z",
                        "created_at": "2026-01-01T00:00:00Z",
                    }
                ]
            )
        ]
    )
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/knowledge/vector-collections")

    assert response.status_code == 200
    collection = response.json()["data"][0]
    assert collection["collection_name"] == "pivot_demo"
    assert collection["embedding_count"] == 12
    assert collection["milvus_configured"] is False
    assert collection["milvus_status"] == "not_configured"
    assert "FROM ai_vector_collection collection" in session.statements[0]


def test_admin_knowledge_upload_publishes_parser_job(tmp_path: Path) -> None:
    session = FakeSession(
        [
            FakeResult(scalar="allow"),
            FakeResult(rows=[_uploaded_document_row()]),
            FakeResult(rows=[_uploaded_asset_row()]),
            FakeResult(rows=[_uploaded_parse_job_row()]),
            FakeResult(
                rows=[
                    {
                        "id": "00000000-0000-0000-0000-000000008001",
                        "tenant_id": "00000000-0000-0000-0000-000000000101",
                    }
                ]
            ),
            FakeResult(),
        ]
    )
    app = create_app(
        Settings(
            env="test",
            database_url=None,
            asset_store_dir=str(tmp_path),
            max_upload_bytes=1024 * 1024,
        )
    )

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/knowledge/upload",
            data={
                "dataset_id": "00000000-0000-0000-0000-000000006101",
                "title": "Handbook",
            },
            files={"file": ("handbook.md", b"# Handbook\nPolicy text", "text/markdown")},
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["document"]["title"] == "Handbook"
    assert data["asset"]["asset_type"] == "source"
    assert data["asset"]["mime_type"] == "text/markdown"
    assert data["parse_job"]["status"] == "queued"
    assert data["scheduler_job_id"] == "00000000-0000-0000-0000-000000008001"
    assert len(data["sha256"]) == 64
    assert "WITH RECURSIVE user_roles" in session.statements[0]
    assert "INSERT INTO ai_document" in session.statements[1]
    assert "INSERT INTO ai_document_asset" in session.statements[2]
    assert "INSERT INTO ai_parse_job" in session.statements[3]
    assert "INSERT INTO sys_job" in session.statements[4]
    assert "INSERT INTO sys_audit_log" in session.statements[5]
    asset_params = session.params[2]
    assert asset_params is not None
    storage_uri = cast(str, asset_params["storage_uri"])
    assert storage_uri.startswith("file://")
    assert Path(storage_uri.removeprefix("file://")).read_bytes() == b"# Handbook\nPolicy text"
    job_params = session.params[4]
    assert job_params is not None
    assert job_params["job_type"] == "parser_job"
    payload = json.loads(cast(str, job_params["payload"]))
    assert payload["parse_job_id"]
    assert payload["document_id"]
    assert payload["input_asset"]["filename"] == "handbook.md"
    assert payload["input_asset"]["mime_type"] == "text/markdown"
    assert payload["input_asset"]["storage_uri"] == storage_uri
    assert payload["input_asset"]["size_bytes"] == len(b"# Handbook\nPolicy text")


def test_admin_knowledge_retrieval_test_uses_keyword_repository_path() -> None:
    session = FakeSession(
        [
            FakeResult(rows=[("00000000-0000-0000-0000-000000006101",)]),
            FakeResult(),
            FakeResult(rows=[_retrieval_hit_row()]),
            FakeResult(),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/knowledge/retrieval-test",
            json={
                "query": "leave policy",
                "dataset_ids": ["00000000-0000-0000-0000-000000006101"],
                "top_k": 5,
                "rerank": True,
            },
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["vector_status"] == "not_configured"
    assert data["keyword_hit_count"] == 1
    assert data["recorded_hit_count"] == 1
    assert data["hits"][0]["document_title"] == "Leave Policy"
    assert "FROM ai_dataset dataset" in session.statements[0]
    assert "FROM ai_model_route route" in session.statements[1]
    assert "FROM ai_chunk chunk" in session.statements[2]
    assert "FROM ai_model_route route" in session.statements[3]
    assert "INSERT INTO ai_retrieval_hit" in session.statements[4]
    assert session.params[0] is not None
    assert session.params[0]["tenant_id"] == "00000000-0000-0000-0000-000000000101"


def test_admin_knowledge_retrieval_test_uses_embedding_and_rerank_routes() -> None:
    session = FakeSession(
        [
            FakeResult(rows=[("00000000-0000-0000-0000-000000006101",)]),
            FakeResult(rows=[_model_profile_row(model_kind="embedding", model_name="embed")]),
            FakeResult(scalar="usage-embedding"),
            FakeResult(rows=[_retrieval_hit_row(sources=["vector"], vector_score=0.92)]),
            FakeResult(rows=[]),
            FakeResult(rows=[_model_profile_row(model_kind="rerank", model_name="rerank")]),
            FakeResult(scalar="usage-rerank"),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/knowledge/retrieval-test",
            json={
                "query": "leave policy",
                "dataset_ids": ["00000000-0000-0000-0000-000000006101"],
                "top_k": 3,
                "rerank": True,
            },
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["vector_status"] == "db_evidence"
    assert data["vector_hit_count"] == 1
    assert data["embedding_model_profile"]["model_name"] == "embed"
    assert data["rerank_model_profile"]["model_name"] == "rerank"
    assert data["hits"][0]["sources"] == ["vector"]
    assert "FROM ai_embedding embedding" in session.statements[3]
    assert "INSERT INTO ai_model_usage" in session.statements[2]
    assert "INSERT INTO ai_model_usage" in session.statements[6]
    assert session.params[7] is not None
    assert session.params[7]["model_profile_id"] == "00000000-0000-0000-0000-000000002001"


def test_admin_knowledge_ask_persists_rag_run_and_conversation_shape() -> None:
    session = FakeSession(
        [
            FakeResult(rows=[("00000000-0000-0000-0000-000000006101",)]),
            FakeResult(),
            FakeResult(rows=[_retrieval_hit_row()]),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult(rows=[_rag_run_row()]),
            FakeResult(scalar="00000000-0000-0000-0000-000000011001"),
            FakeResult(),
            FakeResult(),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/knowledge/ask",
            json={"question": "What is the leave policy?", "top_k": 3, "rerank": True},
        )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["answer"].startswith("What is the leave policy?")
    assert "[1]" in data["answer"]
    assert data["citations"][0]["label"] == "[1]"
    assert data["retrieval"]["returned_hit_count"] == 1
    assert data["feedback"]["useful_url"].endswith("/feedback")
    assert "INSERT INTO ai_run" in session.statements[6]
    assert "INSERT INTO ai_conversation" in session.statements[7]
    assert "INSERT INTO ai_conversation_message" in session.statements[8]
    assert "INSERT INTO ai_conversation_message" in session.statements[9]
    assert "UPDATE ai_conversation" in session.statements[10]


def test_admin_knowledge_conversations_and_feedback_keep_api_shape() -> None:
    session = FakeSession(
        [
            FakeResult(rows=[_conversation_row()]),
            FakeResult(scalar="00000000-0000-0000-0000-000000011002"),
            FakeResult(rows=[_conversation_row(id="00000000-0000-0000-0000-000000011002")]),
            FakeResult(scalar=True),
            FakeResult(rows=[_conversation_message_row()]),
            FakeResult(rows=[_rag_feedback_row()]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        conversations = test_client.get("/api/admin/knowledge/conversations")
        created = test_client.post(
            "/api/admin/knowledge/conversations",
            json={"title": "Policy Q&A", "metadata": {"source": "test"}},
        )
        messages = test_client.get(
            "/api/admin/knowledge/conversations/00000000-0000-0000-0000-000000011001/messages"
        )
        feedback = test_client.post(
            "/api/admin/knowledge/rag-runs/00000000-0000-0000-0000-000000011101/feedback?type=citation_issue",
            json={
                "useful": False,
                "citation_labels": ["[1]"],
                "comment": "citation mismatch",
                "metadata": {"source": "test"},
            },
        )

    assert conversations.status_code == 200
    assert conversations.json()["data"][0]["message_count"] == 2
    assert created.status_code == 200
    assert created.json()["data"]["title"] == "Policy Q&A"
    assert messages.status_code == 200
    assert messages.json()["data"][0]["role"] == "assistant"
    assert feedback.status_code == 200
    assert feedback.json()["data"]["feedback"]["status"] == "recorded"
    assert "FROM ai_conversation conversation" in session.statements[0]
    assert "INSERT INTO ai_conversation" in session.statements[1]
    assert "SELECT EXISTS" in session.statements[3]
    assert "FROM ai_conversation_message message" in session.statements[4]
    assert "UPDATE ai_rag_run" in session.statements[5]
    assert "INSERT INTO sys_audit_log" in session.statements[6]


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _retrieval_hit_row(
    *,
    sources: list[str] | None = None,
    vector_score: float | None = None,
) -> dict[str, Any]:
    return {
        "rank": 1,
        "chunk_id": "00000000-0000-0000-0000-000000010001",
        "dataset_id": "00000000-0000-0000-0000-000000006101",
        "document_id": "00000000-0000-0000-0000-000000007101",
        "document_title": "Leave Policy",
        "content": "Annual leave requires manager approval.",
        "page_no": 1,
        "section_path": "HR / Leave",
        "sources": sources or ["keyword"],
        "vector_score": vector_score,
        "keyword_score": 2.0,
        "hybrid_score": vector_score or 2.0,
        "rerank_score": None,
    }


def _model_profile_row(*, model_kind: str, model_name: str) -> dict[str, Any]:
    return {
        "provider_type": "mock",
        "deployment_id": "00000000-0000-0000-0000-000000002101",
        "model_profile_id": "00000000-0000-0000-0000-000000002001",
        "model_name": model_name,
        "model_kind": model_kind,
        "cost_spec": {"unit": "token", "input_per_1k": 0, "output_per_1k": 0},
    }


def _uploaded_document_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000007101",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "dataset_id": "00000000-0000-0000-0000-000000006101",
        "title": "Handbook",
        "status": "uploaded",
    }


def _uploaded_asset_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000007201",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "document_id": "00000000-0000-0000-0000-000000007101",
        "asset_type": "source",
        "storage_uri": "file:///tmp/handbook.md",
        "mime_type": "text/markdown",
        "size_bytes": len(b"# Handbook\nPolicy text"),
    }


def _uploaded_parse_job_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000007301",
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "document_id": "00000000-0000-0000-0000-000000007101",
        "status": "queued",
        "parser_type": "auto",
    }


def _rag_run_row() -> dict[str, Any]:
    return {
        "run_id": "00000000-0000-0000-0000-000000011100",
        "trace_id": "trace-00000000-0000-0000-0000-000000011100",
        "rag_run_id": "00000000-0000-0000-0000-000000011101",
    }


def _conversation_row(id: str = "00000000-0000-0000-0000-000000011001") -> dict[str, Any]:
    return {
        "id": id,
        "title": "Policy Q&A",
        "status": "active",
        "message_count": 2,
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:01+00:00",
    }


def _conversation_message_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000011201",
        "conversation_id": "00000000-0000-0000-0000-000000011001",
        "run_id": "00000000-0000-0000-0000-000000011100",
        "rag_run_id": "00000000-0000-0000-0000-000000011101",
        "role": "assistant",
        "content": "Annual leave requires manager approval. [1]",
        "citations": [{"label": "[1]"}],
        "metadata": {"source": "rag.answer"},
        "created_at": "2026-06-27T00:00:01+00:00",
    }


def _rag_feedback_row() -> dict[str, Any]:
    return {
        "rag_run_id": "00000000-0000-0000-0000-000000011101",
        "run_id": "00000000-0000-0000-0000-000000011100",
        "trace_id": "trace-00000000-0000-0000-0000-000000011100",
        "feedback": {"status": "recorded", "current": {"type": "citation_issue"}},
    }
