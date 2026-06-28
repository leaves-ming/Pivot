from __future__ import annotations

import json
from typing import Any, Mapping, Optional, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.application.agent import AgentApplicationService
from pivot.application.agent_queue import AgentQueueApplicationService
from pivot.application.model import ModelApplicationService
from pivot.application.production import metrics_text, production_readiness_report
from pivot.domain.agent import AgentQueueRun, ProviderCallLeaseSummary
from pivot.domain.permission import ResourcePermissionRequest
from pivot.domain.production import (
    DatabaseReadiness,
    PerformanceMetricRow,
    ProductionMetricsSnapshot,
    ProductionPolicyViolationCounts,
    ProductionReadinessCounters,
)
from pivot.infrastructure.repositories.agent import AgentRepository
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.connectors import ConnectorRepository
from pivot.infrastructure.repositories.delivery import DeliveryRepository
from pivot.infrastructure.repositories.eval import EvalRepository
from pivot.infrastructure.repositories.identity import IdentityRepository
from pivot.infrastructure.repositories.knowledge import KnowledgeRepository
from pivot.infrastructure.repositories.model import ModelRepository
from pivot.infrastructure.repositories.permission import PermissionRepository, permission_candidates
from pivot.infrastructure.repositories.production import ProductionRepository
from pivot.infrastructure.repositories.run_graph import RunGraphRepository
from pivot.infrastructure.repositories.scheduler import SchedulerRepository
from pivot.infrastructure.repositories.tenant import TenantRepository
from pivot.infrastructure.repositories.tooling import ToolingRepository
from pivot.infrastructure.schema import SchemaReadiness
from pivot.settings import Settings


class FakeResult:
    def __init__(
        self,
        rows: Optional[list[Mapping[str, Any]]] = None,
        scalar: Optional[object] = None,
        rowcount: int = 0,
    ) -> None:
        self.rows = rows or []
        self.scalar = scalar
        self.rowcount = rowcount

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


@pytest.mark.asyncio
async def test_tenant_repository_owns_tenant_list_sql() -> None:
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

    tenants = await TenantRepository(cast(AsyncSession, session)).list_tenants()

    assert tenants[0].code == "demo"
    assert "FROM sys_tenant" in session.statements[0]


@pytest.mark.asyncio
async def test_identity_repository_binds_tenant_and_provider_filters() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "account-1",
                        "provider_id": "provider-1",
                        "external_subject": "github:user",
                        "user_id": "user-1",
                        "metadata": {"login": "user"},
                        "last_login_recorded": True,
                    }
                ]
            )
        ]
    )

    account = await IdentityRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).github_account("user-1")

    assert account is not None
    assert account.external_subject == "github:user"
    assert "FROM sys_external_account account" in session.statements[0]
    assert session.params[0] == {
        "tenant_id": "tenant-1",
        "user_id": "user-1",
        "provider_type": "github",
    }


@pytest.mark.asyncio
async def test_scheduler_repository_claim_uses_tenant_guarded_queue_query() -> None:
    session = FakeSession([FakeResult([])])

    job = await SchedulerRepository(cast(AsyncSession, session), "tenant-1").claim_job(
        queue="default",
        worker_id="worker-1",
    )

    assert job is None
    assert "FOR UPDATE SKIP LOCKED" in session.statements[0]
    assert session.params[0] is not None
    assert session.params[0]["tenant_id"] == "tenant-1"


@pytest.mark.asyncio
async def test_scheduler_repository_completion_retry_and_dead_letter_are_tenant_bound() -> None:
    running_row = {
        "id": "job-1",
        "tenant_id": "tenant-1",
        "job_type": "parser_job",
        "queue": "default",
        "status": "running",
        "retry_count": 0,
        "max_retries": 2,
        "locked_by": "worker-1",
        "heartbeat_recorded": True,
    }
    session = FakeSession(
        [
            FakeResult([running_row | {"status": "succeeded", "locked_by": None}]),
            FakeResult([running_row]),
            FakeResult([running_row | {"status": "queued", "retry_count": 1}]),
            FakeResult([running_row | {"status": "dead_letter", "retry_count": 2}]),
            FakeResult([]),
            FakeResult(
                [
                    {
                        "id": "dead-letter-1",
                        "job_id": "job-1",
                        "reason": "permanent error",
                    }
                ]
            ),
        ]
    )
    repository = SchedulerRepository(cast(AsyncSession, session), "tenant-1")

    completed = await repository.complete_job("job-1", "worker-1", "done")
    running = await repository.running_job("job-1", "worker-1")
    retry = await repository.release_for_retry("job-1", "worker-1", "retry", 10)
    dead_letter_job = await repository.move_to_dead_letter(
        current=running,
        worker_id="worker-1",
        reason="permanent error",
    )
    await repository.insert_dead_letter("job-1", "permanent error")
    dead_letter = await repository.dead_letter_for_job("job-1")

    assert completed.status == "succeeded"
    assert retry.status == "queued"
    assert dead_letter_job.status == "dead_letter"
    assert dead_letter.reason == "permanent error"
    assert "completed_at = now()" in session.statements[0]
    assert (
        "run_after = now() + (:retry_after_seconds * interval '1 second')"
        in (session.statements[2])
    )
    assert "INSERT INTO sys_job_dead_letter" in session.statements[4]
    assert "JOIN sys_job job ON job.id = dead_letter.job_id" in session.statements[5]
    assert all(
        params is not None and params["tenant_id"] == "tenant-1" for params in session.params
    )


@pytest.mark.asyncio
async def test_model_repository_resolves_route_and_records_usage_with_tenant_guard() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "provider_type": "openai-compatible",
                        "deployment_id": "deployment-1",
                        "model_profile_id": "profile-1",
                        "model_name": "demo-chat-model",
                        "model_kind": "llm",
                        "cost_spec": {"unit": "token", "input_per_1k": 0, "output_per_1k": 0},
                    }
                ]
            ),
            FakeResult(scalar="usage-1"),
        ]
    )
    repository = ModelRepository(cast(AsyncSession, session), "tenant-1")

    resolved = await repository.resolve_model_profile(task="rag.answer", model_kind="llm")
    assert resolved is not None
    usage_id = await repository.record_model_usage(
        profile=resolved.profile,
        task="rag.answer",
        input_units=128,
        output_units=64,
        estimated_cost=0.0,
        latency_ms=12,
    )

    assert resolved.profile.model_name == "demo-chat-model"
    assert usage_id == "usage-1"
    assert "JOIN ai_model_provider provider" in session.statements[0]
    assert "route.tenant_id = CAST(:tenant_id AS uuid)" in session.statements[0]
    assert "INSERT INTO ai_model_usage" in session.statements[1]
    assert session.params[0] == {
        "tenant_id": "tenant-1",
        "task": "rag.answer",
        "model_kind": "llm",
    }
    assert session.params[1] is not None
    assert session.params[1]["tenant_id"] == "tenant-1"
    assert session.params[1]["model_profile_id"] == "profile-1"


@pytest.mark.asyncio
async def test_model_application_exposes_route_health_via_provider_adapter() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "provider_type": "openai-compatible",
                        "deployment_id": "deployment-1",
                        "model_profile_id": "profile-1",
                        "model_name": "demo-chat-model",
                        "model_kind": "llm",
                        "cost_spec": {"unit": "token", "input_per_1k": 0, "output_per_1k": 0},
                    }
                ]
            )
        ]
    )
    service = ModelApplicationService(ModelRepository(cast(AsyncSession, session), "tenant-1"))

    health = await service.route_health(task="rag.answer", model_kind="llm")

    assert health.profile.model_profile_id == "profile-1"
    assert health.status == "Unknown"
    assert health.message == "OpenAI-compatible adapter skeleton is not wired to an HTTP client yet"
    assert "FROM ai_model_route route" in session.statements[0]
    assert session.params[0] == {
        "tenant_id": "tenant-1",
        "task": "rag.answer",
        "model_kind": "llm",
    }


@pytest.mark.asyncio
async def test_connector_repository_binds_tenant_for_summary_secret_and_group_queries() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "connector-1",
                        "code": "github_connector",
                        "provider": "github",
                        "auth_type": "user_token_or_github_app",
                        "config_schema": {"type": "object"},
                        "enabled": True,
                        "credential_count": 0,
                        "created_at": "2026-06-28T00:00:00Z",
                        "updated_at": "2026-06-28T00:00:00Z",
                    }
                ]
            ),
            FakeResult(scalar=1),
            FakeResult(scalar="secret-1"),
            FakeResult(scalar="credential-1"),
            FakeResult(
                [
                    {
                        "id": "group-1",
                        "connector_id": "connector-2",
                        "name": "Training",
                        "chat_id": "oc_demo",
                        "message_template": "{{message}}",
                        "enabled": True,
                        "metadata": {},
                        "created_at": "2026-06-28T00:00:00Z",
                        "updated_at": "2026-06-28T00:00:00Z",
                    }
                ]
            ),
        ]
    )
    repository = ConnectorRepository(cast(AsyncSession, session), "tenant-1")

    summary = await repository.github_summary()
    secret_id = await repository.create_secret(
        scope_type="user",
        scope_id="user-1",
        key_name="github.connector.user_token",
        plaintext="ghp_demo_token",
        created_by="user-1",
    )
    credential_id = await repository.upsert_credential(
        connector_id="connector-1",
        scope_type="user",
        scope_id="user-1",
        auth_type="user_token",
        secret_ref=secret_id,
        scopes=["repo:read"],
    )
    groups = await repository.list_feishu_groups(connector_id="connector-2")

    assert summary is not None
    assert summary.code == "github_connector"
    assert credential_id == "credential-1"
    assert groups[0].chat_id == "oc_demo"
    assert "FROM ai_connector connector" in session.statements[0]
    assert "INSERT INTO sys_secret" in session.statements[2]
    assert "INSERT INTO ai_connector_credential" in session.statements[3]
    assert "FROM ai_feishu_group_config group_config" in session.statements[4]
    assert session.params[0] == {
        "tenant_id": "tenant-1",
        "connector_code": "github_connector",
    }
    assert session.params[2] is not None
    assert session.params[2]["masked_value"] == "gh********oken"
    assert session.params[3] is not None
    assert session.params[3]["tenant_id"] == "tenant-1"
    assert session.params[4] == {"tenant_id": "tenant-1", "connector_id": "connector-2"}


@pytest.mark.asyncio
async def test_knowledge_repository_lists_acl_filtered_datasets() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "dataset-1",
                        "tenant_id": "tenant-1",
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

    datasets = await KnowledgeRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).list_datasets("user-1")

    assert datasets[0].name == "Policies"
    assert "WITH user_roles AS" in session.statements[0]
    assert "FROM ai_dataset dataset" in session.statements[0]
    assert "permission.effect = 'deny'" in session.statements[0]
    assert session.params[0] == {"tenant_id": "tenant-1", "user_id": "user-1"}


@pytest.mark.asyncio
async def test_knowledge_repository_create_dataset_grants_owner_permissions() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "dataset-1",
                        "tenant_id": "tenant-1",
                        "name": "Policies",
                        "description": None,
                        "status": "draft",
                        "visibility": "private",
                        "document_count": 0,
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-01-01T00:00:00Z",
                    }
                ]
            ),
            FakeResult(),
            FakeResult(),
        ]
    )

    dataset = await KnowledgeRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).create_dataset(
        user_id="user-1",
        name="Policies",
        description=None,
        visibility="private",
    )

    assert dataset.status == "draft"
    assert "INSERT INTO ai_dataset" in session.statements[0]
    assert "INSERT INTO sys_resource_permission" in session.statements[1]
    assert session.params[1] is not None
    assert session.params[1]["permission"] == "read"
    assert session.params[2] is not None
    assert session.params[2]["permission"] == "manage"


@pytest.mark.asyncio
async def test_knowledge_repository_documents_parse_jobs_and_vectors_are_tenant_bound() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "document-1",
                        "dataset_id": "dataset-1",
                        "title": "Handbook",
                        "source_uri": "s3://docs/handbook.pdf",
                        "status": "uploaded",
                        "asset_count": 1,
                        "parse_job_id": "parse-job-1",
                        "parse_status": "succeeded",
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-01-02T00:00:00Z",
                    }
                ]
            ),
            FakeResult(
                [
                    {
                        "id": "parse-job-1",
                        "document_id": "document-1",
                        "status": "succeeded",
                        "parser_type": "pdf",
                        "input_asset_id": "asset-in",
                        "output_asset_id": "asset-out",
                        "error_message": None,
                        "retry_count": 0,
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-01-02T00:00:00Z",
                    }
                ]
            ),
            FakeResult(
                [
                    {
                        "id": "collection-1",
                        "collection_name": "pivot_demo",
                        "model_profile_id": "model-1",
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
            ),
        ]
    )
    repository = KnowledgeRepository(cast(AsyncSession, session), "tenant-1")

    documents = await repository.list_documents("dataset-1")
    parse_job = await repository.parse_job_by_id("parse-job-1")
    collections = await repository.vector_collection_rows()

    assert documents[0].parse_status == "succeeded"
    assert parse_job is not None
    assert parse_job.document_id == "document-1"
    assert collections[0].embedding_count == 12
    assert "FROM ai_document document" in session.statements[0]
    assert "FROM ai_parse_job parse_job" in session.statements[1]
    assert "FROM ai_vector_collection collection" in session.statements[2]
    assert all(
        params is not None and params["tenant_id"] == "tenant-1" for params in session.params
    )


@pytest.mark.asyncio
async def test_knowledge_repository_upload_publisher_is_tenant_bound() -> None:
    session = FakeSession(
        [
            FakeResult([_knowledge_uploaded_document_row()]),
            FakeResult([_knowledge_uploaded_asset_row()]),
            FakeResult([_knowledge_uploaded_parse_job_row()]),
            FakeResult([{"id": "job-1", "tenant_id": "tenant-1"}]),
        ]
    )
    repository = KnowledgeRepository(cast(AsyncSession, session), "tenant-1")

    response = await repository.create_uploaded_document(
        user_id="user-1",
        dataset_id="dataset-1",
        document_id="document-1",
        asset_id="asset-1",
        parse_job_id="parse-job-1",
        title="Handbook",
        filename="handbook.md",
        mime_type="text/markdown",
        size_bytes=128,
        storage_uri="file:///tmp/handbook.md",
        sha256="abc123",
    )

    assert response.document.id == "document-1"
    assert response.asset.asset_type == "source"
    assert response.parse_job.status == "queued"
    assert response.scheduler_job_id == "job-1"
    assert "INSERT INTO ai_document" in session.statements[0]
    assert "INSERT INTO ai_document_asset" in session.statements[1]
    assert "INSERT INTO ai_parse_job" in session.statements[2]
    assert "INSERT INTO sys_job" in session.statements[3]
    assert all(
        params is not None and params["tenant_id"] == "tenant-1" for params in session.params
    )
    payload = json.loads(cast(str, session.params[3]["payload"]))
    assert payload["parse_job_id"] == "parse-job-1"
    assert payload["input_asset"]["storage_uri"] == "file:///tmp/handbook.md"
    assert session.params[3]["job_type"] == "parser_job"


@pytest.mark.asyncio
async def test_eval_repository_reads_datasets_cases_runs_and_trends_with_tenant_guard() -> None:
    session = FakeSession(
        [
            FakeResult([_eval_dataset_row()]),
            FakeResult([_eval_case_row()]),
            FakeResult([_eval_run_row()]),
            FakeResult([_eval_result_row()]),
            FakeResult(
                [
                    {
                        "bucket_date": "2026-06-27",
                        "run_count": 1,
                        "average_score": 1.0,
                        "passed_count": 1,
                        "failed_count": 0,
                    }
                ]
            ),
        ]
    )
    repository = EvalRepository(cast(AsyncSession, session), "tenant-1")

    datasets = await repository.list_datasets()
    cases = await repository.list_cases("dataset-1")
    runs = await repository.list_runs()
    results = await repository.results_for_run("run-1")
    trends = await repository.metric_trends("dataset-1")

    assert datasets[0].code == "training_smoke"
    assert cases[0].case_type == "intent"
    assert runs[0].status == "succeeded"
    assert results[0].metrics == {"score": 1.0}
    assert trends[0].bucket_date == "2026-06-27"
    assert "FROM ai_eval_dataset dataset" in session.statements[0]
    assert "JOIN ai_eval_dataset dataset" in session.statements[1]
    assert "FROM ai_eval_run run" in session.statements[2]
    assert "FROM ai_eval_result result" in session.statements[3]
    assert "date_trunc('day', run.created_at)" in session.statements[4]
    assert all(
        params is not None and params["tenant_id"] == "tenant-1" for params in session.params
    )


@pytest.mark.asyncio
async def test_eval_repository_write_surface_is_tenant_bound() -> None:
    session = FakeSession(
        [
            FakeResult(scalar="dataset-1"),
            FakeResult([_eval_dataset_row()]),
            FakeResult(scalar="case-1"),
            FakeResult([_eval_case_row()]),
            FakeResult(scalar="run-1"),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult(scalar="case-1"),
        ]
    )
    repository = EvalRepository(cast(AsyncSession, session), "tenant-1")

    dataset = await repository.create_dataset(
        code="training_smoke",
        name="Training Smoke",
        description="M5 eval smoke",
    )
    case = await repository.create_case(
        dataset_id=dataset.id,
        case_type="intent",
        input={"input": "generate quiz"},
        expected={"intent": "quiz_generation"},
        metadata={},
    )
    run_id = await repository.create_run(
        dataset_id=dataset.id,
        user_id="user-1",
        case_count=1,
        config={"mode": "smoke"},
        status="queued",
    )
    await repository.start_run(run_id)
    await repository.insert_result(
        run_id=run_id,
        case_id=case.id,
        status="passed",
        metrics={"score": 1.0},
        output={"ok": True},
        error_message=None,
    )
    await repository.finish_run(
        run_id=run_id,
        status="succeeded",
        summary={"average_score": 1.0},
    )
    reviewed_id = await repository.review_case(
        user_id="user-1",
        case_id=case.id,
        status="approved",
        review_note="ok",
    )

    assert dataset.id == "dataset-1"
    assert case.id == "case-1"
    assert run_id == "run-1"
    assert reviewed_id == "case-1"
    assert "INSERT INTO ai_eval_dataset" in session.statements[0]
    assert "INSERT INTO ai_eval_case" in session.statements[2]
    assert "INSERT INTO ai_eval_run" in session.statements[4]
    assert session.params[4] is not None
    assert session.params[4]["status"] == "queued"
    assert "UPDATE ai_eval_run" in session.statements[5]
    assert "worker_started_at" in session.statements[5]
    assert "INSERT INTO ai_eval_result" in session.statements[6]
    assert "UPDATE ai_eval_run" in session.statements[7]
    assert "UPDATE ai_eval_case eval_case" in session.statements[8]
    assert all(
        params is not None and params["tenant_id"] == "tenant-1" for params in session.params
    )


@pytest.mark.asyncio
async def test_production_repository_reads_tenant_scoped_policies() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "policy_type": "network",
                        "name": "Private egress",
                        "enabled": True,
                        "config": {},
                    }
                ]
            )
        ]
    )

    policies = await ProductionRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).security_policies()

    assert policies[0]["name"] == "Private egress"
    assert "FROM ai_security_policy" in session.statements[0]
    assert session.params[0] == {"tenant_id": "tenant-1"}


@pytest.mark.asyncio
async def test_production_repository_metrics_snapshot_uses_tenant_bound_sql() -> None:
    session = FakeSession([FakeResult(scalar=value) for value in range(1, 17)])

    snapshot = await ProductionRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).metrics_snapshot()

    assert snapshot.run_count == 1
    assert snapshot.model_cost_daily == 16
    assert "FROM ai_run" in session.statements[0]
    assert "FROM ai_model_usage" in session.statements[-1]
    assert all(params == {"tenant_id": "tenant-1"} for params in session.params)


@pytest.mark.asyncio
async def test_production_repository_readiness_counters_use_tenant_bound_sql() -> None:
    session = FakeSession([FakeResult(scalar=value) for value in range(1, 9)])

    counters = await ProductionRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).readiness_counters()

    assert counters.active_model_routes == 1
    assert counters.rollback_required_rollouts == 8
    assert "JOIN ai_model_route route" in session.statements[1]
    assert "next_retry_at < now()" in session.statements[5]
    assert all(params == {"tenant_id": "tenant-1"} for params in session.params)


@pytest.mark.asyncio
async def test_production_repository_policy_violation_counts_use_tenant_bound_sql() -> None:
    session = FakeSession([FakeResult(scalar=value) for value in range(1, 7)])

    counts = await ProductionRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).policy_violation_counts()

    assert counts.public_links_without_expiry == 1
    assert counts.webhooks_without_secret == 6
    assert "FROM ai_public_link" in session.statements[0]
    assert "signature_secret_ref IS NULL" in session.statements[-1]
    assert all(params == {"tenant_id": "tenant-1"} for params in session.params)


@pytest.mark.asyncio
async def test_production_repository_performance_metric_rows_match_contract_read_model() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "scenario": 'chat "p95"',
                        "target_p95_ms": 1200,
                        "last_p95_ms": 987.5,
                    }
                ]
            )
        ]
    )

    rows = await ProductionRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).performance_metric_rows()

    assert rows == [
        PerformanceMetricRow(
            scenario='chat "p95"',
            target_p95_ms=1200,
            last_p95_ms=987.5,
        )
    ]
    assert "NULLIF(last_measured->>'p95_ms', '')::float8" in session.statements[0]
    assert session.params[0] == {"tenant_id": "tenant-1"}


@pytest.mark.asyncio
async def test_delivery_repository_reads_tenant_scoped_applies() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "apply-1",
                        "template_id": "template-1",
                        "template_code": "training-app",
                        "tenant_id": "tenant-1",
                        "mode": "dry_run",
                        "status": "succeeded",
                        "plan": {"items": []},
                        "result": {"dry_run": True},
                        "manual_steps": [],
                        "applied_by": "user-1",
                        "created_at": "2026-06-27T00:00:00+00:00",
                        "finished_at": "2026-06-27T00:00:01+00:00",
                    }
                ]
            )
        ]
    )

    applies = await DeliveryRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).list_applies()

    assert applies[0].template_code == "training-app"
    assert "FROM ai_delivery_apply apply" in session.statements[0]
    assert session.params[0] == {"tenant_id": "tenant-1"}


@pytest.mark.asyncio
async def test_tooling_repository_reads_tools_and_calls_with_tenant_guard() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "tool-1",
                        "code": "mock_echo",
                        "name": "Mock Echo",
                        "description": "Echoes input",
                        "tool_type": "function",
                        "input_schema": {},
                        "output_schema": {},
                        "permission_code": "ai:tools:manage",
                        "risk_level": "low",
                        "approval_policy": {"mode": "auto"},
                        "timeout_seconds": 10,
                        "metadata": {"executor": "mock_function"},
                        "enabled": True,
                        "created_at": "2026-06-27T00:00:00+00:00",
                        "updated_at": "2026-06-27T00:00:00+00:00",
                    }
                ]
            ),
            FakeResult(
                [
                    {
                        "id": "call-1",
                        "tenant_id": "tenant-1",
                        "tool_id": "tool-1",
                        "tool_code": "mock_echo",
                        "tool_name": "Mock Echo",
                        "status": "succeeded",
                        "input": {"message": "hello"},
                        "output": {"result": "mock_echo executed"},
                        "risk_result": {"risk_level": "low"},
                        "approved_by": None,
                        "cost": "0",
                        "latency_ms": 1,
                        "error_message": None,
                        "metadata": {},
                        "created_at": "2026-06-27T00:00:00+00:00",
                        "finished_at": "2026-06-27T00:00:01+00:00",
                    }
                ]
            ),
        ]
    )
    repository = ToolingRepository(cast(AsyncSession, session), "tenant-1")

    tools = await repository.list_tools()
    calls = await repository.list_tool_calls()

    assert tools[0].code == "mock_echo"
    assert calls[0].tool_code == "mock_echo"
    assert "FROM ai_tool tool" in session.statements[0]
    assert (
        "(tool.tenant_id = CAST(:tenant_id AS uuid) OR tool.tenant_id IS NULL)"
        in (session.statements[0])
    )
    assert "FROM ai_tool_call tool_call" in session.statements[1]
    assert "tool_call.tenant_id = CAST(:tenant_id AS uuid)" in session.statements[1]
    assert session.params == [{"tenant_id": "tenant-1"}, {"tenant_id": "tenant-1"}]


@pytest.mark.asyncio
async def test_run_graph_repository_step_and_event_queries_are_tenant_guarded() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "step-1",
                        "run_id": "run-1",
                        "parent_step_id": None,
                        "step_type": "model_call",
                        "status": "succeeded",
                    }
                ]
            ),
            FakeResult(
                [
                    {
                        "id": "event-1",
                        "run_id": "run-1",
                        "step_id": None,
                        "sequence_no": 1,
                        "event_type": "run_created",
                    }
                ]
            ),
        ]
    )
    repository = RunGraphRepository(cast(AsyncSession, session), "tenant-1")

    steps = await repository.list_run_steps("run-1")
    events = await repository.list_run_events("run-1")

    assert steps[0].id == "step-1"
    assert events[0].id == "event-1"
    assert "JOIN ai_run run ON run.id = step.run_id" in session.statements[0]
    assert "run.tenant_id = CAST(:tenant_id AS uuid)" in session.statements[0]
    assert "JOIN ai_run run ON run.id = event.run_id" in session.statements[1]
    assert "run.tenant_id = CAST(:tenant_id AS uuid)" in session.statements[1]
    assert session.params == [
        {"tenant_id": "tenant-1", "run_id": "run-1"},
        {"tenant_id": "tenant-1", "run_id": "run-1"},
    ]


@pytest.mark.asyncio
async def test_run_graph_repository_trace_queries_are_tenant_guarded() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "bundle-1",
                        "tenant_id": "tenant-1",
                        "run_id": "run-1",
                        "trace_id": "trace-1",
                        "bundle_type": "run_graph",
                        "status": "captured",
                        "summary": {"event_count": 1},
                        "captured_at": "2026-06-27T00:00:00+00:00",
                        "updated_at": "2026-06-27T00:00:00+00:00",
                    }
                ]
            ),
            FakeResult(
                [
                    {
                        "id": "replay-1",
                        "tenant_id": "tenant-1",
                        "trace_bundle_id": "bundle-1",
                        "source_run_id": "run-1",
                        "replay_run_id": None,
                        "status": "planned",
                        "config": {"mode": "deterministic"},
                        "result": {"message": "queued"},
                        "requested_by": "user-1",
                        "started_at": None,
                        "finished_at": None,
                        "created_at": "2026-06-27T00:00:00+00:00",
                        "updated_at": "2026-06-27T00:00:00+00:00",
                    }
                ]
            ),
            FakeResult(
                [
                    {
                        "id": "capture-1",
                        "tenant_id": "tenant-1",
                        "trace_bundle_id": "bundle-1",
                        "eval_dataset_id": None,
                        "eval_case_id": None,
                        "eval_run_id": None,
                        "capture_type": "trace_replay",
                        "status": "draft",
                        "input": {"trace_bundle_id": "bundle-1"},
                        "expected": {},
                        "metadata": {},
                        "created_by": "user-1",
                        "applied_at": None,
                        "created_at": "2026-06-27T00:00:00+00:00",
                        "updated_at": "2026-06-27T00:00:00+00:00",
                    }
                ]
            ),
        ]
    )
    repository = RunGraphRepository(cast(AsyncSession, session), "tenant-1")

    bundles = await repository.list_trace_bundles()
    replay = await repository.insert_trace_replay(
        bundle_id="bundle-1",
        source_run_id="run-1",
        config={"mode": "deterministic"},
        result={"message": "queued"},
        user_id="user-1",
    )
    capture = await repository.insert_eval_capture(
        bundle_id="bundle-1",
        eval_dataset_id=None,
        eval_case_id=None,
        eval_run_id=None,
        capture_type="trace_replay",
        input={"trace_bundle_id": "bundle-1"},
        expected={},
        metadata={},
        user_id="user-1",
    )

    assert bundles[0].id == "bundle-1"
    assert replay.id == "replay-1"
    assert capture.id == "capture-1"
    assert "FROM ai_trace_bundle" in session.statements[0]
    assert "tenant_id = CAST(:tenant_id AS uuid)" in session.statements[0]
    assert "INSERT INTO ai_trace_replay" in session.statements[1]
    assert "CAST(:tenant_id AS uuid)" in session.statements[1]
    assert "INSERT INTO ai_eval_capture" in session.statements[2]
    assert "CAST(:tenant_id AS uuid)" in session.statements[2]
    assert session.params[0] == {"tenant_id": "tenant-1"}
    assert session.params[1] is not None
    assert session.params[1]["tenant_id"] == "tenant-1"
    assert session.params[2] is not None
    assert session.params[2]["tenant_id"] == "tenant-1"


@pytest.mark.asyncio
async def test_run_graph_repository_eval_capture_reference_checks_are_tenant_guarded() -> None:
    session = FakeSession(
        [
            FakeResult(scalar=True),
            FakeResult(scalar=False),
            FakeResult(scalar=True),
        ]
    )
    repository = RunGraphRepository(cast(AsyncSession, session), "tenant-1")

    dataset_exists = await repository.eval_dataset_exists("dataset-1")
    case_exists = await repository.eval_case_exists("case-1", "dataset-1")
    run_exists = await repository.eval_run_exists("eval-run-1", None)

    assert dataset_exists is True
    assert case_exists is False
    assert run_exists is True
    assert "FROM ai_eval_dataset" in session.statements[0]
    assert "JOIN ai_eval_dataset dataset" in session.statements[1]
    assert "FROM ai_eval_run" in session.statements[2]
    assert all(params is not None for params in session.params)
    assert all(params["tenant_id"] == "tenant-1" for params in session.params if params)


@pytest.mark.asyncio
async def test_agent_repository_lists_provider_call_leases_without_prompt_payload_columns() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "lease-1",
                        "tenant_id": "tenant-1",
                        "run_id": "run-1",
                        "agent_run_id": "agent-run-1",
                        "step_id": None,
                        "model_profile_id": "profile-1",
                        "provider_type": "openai",
                        "provider_request_id": None,
                        "lease_owner": "agent-runtime-sync",
                        "status": "active",
                        "heartbeat_at": "2026-06-26T00:00:00+00:00",
                        "expires_at": "2026-06-26T00:05:00+00:00",
                        "cancel_requested_at": None,
                        "completed_at": None,
                        "error_message": None,
                        "metadata": {"route": "agent.default"},
                        "created_at": "2026-06-26T00:00:00+00:00",
                        "updated_at": "2026-06-26T00:00:00+00:00",
                    }
                ]
            )
        ]
    )

    leases = await AgentRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).list_provider_call_leases()

    assert leases[0].id == "lease-1"
    assert "FROM ai_provider_call_lease" in session.statements[0]
    assert "prompt" not in session.statements[0].lower()
    assert "secret" not in session.statements[0].lower()
    assert session.params[0] == {"tenant_id": "tenant-1"}


@pytest.mark.asyncio
async def test_agent_repository_reads_runs_and_trace_with_tenant_guard() -> None:
    session = FakeSession(
        [
            FakeResult([_agent_run_row()]),
            FakeResult([_agent_run_row()]),
            FakeResult([_agent_trace_row()]),
        ]
    )
    repository = AgentRepository(cast(AsyncSession, session), "tenant-1")

    runs = await repository.list_runs()
    run = await repository.find_run("agent-run-1")
    trace = await repository.list_trace_events("agent-run-1")

    assert runs[0].id == "agent-run-1"
    assert run is not None
    assert run.intent == "answer-customer"
    assert trace[0].event_type == "agent.run.started"
    assert "FROM ai_agent_run" in session.statements[0]
    assert "tenant_id = CAST(:tenant_id AS uuid)" in session.statements[0]
    assert "FROM ai_agent_run" in session.statements[1]
    assert "AND id = CAST(:agent_run_id AS uuid)" in session.statements[1]
    assert "FROM ai_agent_trace" in session.statements[2]
    assert "agent_run_id = CAST(:agent_run_id AS uuid)" in session.statements[2]
    assert session.params == [
        {"tenant_id": "tenant-1"},
        {"tenant_id": "tenant-1", "agent_run_id": "agent-run-1"},
        {"tenant_id": "tenant-1", "agent_run_id": "agent-run-1"},
    ]


@pytest.mark.asyncio
async def test_agent_repository_lists_approval_queue_with_tenant_guard() -> None:
    session = FakeSession([FakeResult([_approval_queue_row()])])

    approvals = await AgentRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).list_approval_queue()

    assert approvals[0].agent_run_id == "agent-run-1"
    assert approvals[0].agent_code == "training_agent"
    assert approvals[0].requested_input_schema["required"] == ["approved"]
    assert "FROM ai_agent_run agent_run" in session.statements[0]
    assert "JOIN ai_agent agent ON agent.id = agent_run.agent_id" in session.statements[0]
    assert "FROM ai_run_pause" in session.statements[0]
    assert "agent_run.tenant_id = CAST(:tenant_id AS uuid)" in session.statements[0]
    assert "resume_token_hash" not in session.statements[0]
    assert session.params[0] == {"tenant_id": "tenant-1"}


@pytest.mark.asyncio
async def test_agent_repository_provider_lease_cancel_records_native_cancel_evidence() -> None:
    session = FakeSession([FakeResult(scalar="lease-1")])

    lease_id = await AgentRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).request_provider_call_lease_cancel("lease-1")

    assert lease_id == "lease-1"
    assert "native_cancel" in session.statements[0]
    assert "provider native cancel is not configured" in session.statements[0]
    assert session.params[0] == {"tenant_id": "tenant-1", "lease_id": "lease-1"}


@pytest.mark.asyncio
async def test_agent_repository_records_resume_and_cancel_queue_lifecycle() -> None:
    session = FakeSession(_empty_results(5))
    repository = AgentRepository(cast(AsyncSession, session), "tenant-1")

    await repository.mark_resume_requested(
        agent_run_id="agent-run-1",
        run_id="run-1",
        approved=True,
        has_resume_token=True,
    )
    await repository.mark_resume_approved(agent_run_id="agent-run-1", run_id="run-1")
    await repository.record_agent_cancel_requested(
        agent_run_id="agent-run-1",
        run_id="run-1",
        reason="requested_by_user",
    )

    assert session.params[0] is not None
    assert session.params[0]["status"] == "requeue_requested"
    assert session.params[0]["payload"] == (
        '{"status_reason": "resume_requested", "approved": true, "has_resume_token": true}'
    )
    assert session.params[1] is not None
    assert session.params[1]["event_type"] == "agent.run.resume_requested"
    assert session.params[2] is not None
    assert session.params[2]["status"] == "running"
    assert session.params[2]["payload"] == '{"status_reason": "resume_approved"}'
    assert session.params[3] is not None
    assert session.params[3]["status"] == "cancelled"
    assert session.params[3]["payload"] == '{"status_reason": "requested_by_user"}'
    assert session.params[4] is not None
    assert session.params[4]["event_type"] == "agent.run.cancelled"


@pytest.mark.asyncio
async def test_agent_repository_provider_lease_runtime_methods() -> None:
    session = FakeSession([FakeResult(scalar="lease-1"), *_empty_results(2)])
    repository = AgentRepository(cast(AsyncSession, session))

    lease_id = await repository.create_provider_call_lease(
        tenant_id="tenant-1",
        run_id="run-1",
        agent_run_id="agent-run-1",
        step_id="step-1",
        model_profile_id="profile-1",
        provider_type="openai",
        metadata={"task": "agent.planner"},
    )
    await repository.heartbeat_provider_call_lease("lease-1")
    await repository.finish_provider_call_lease(
        lease_id="lease-1",
        status="completed",
        error_message=None,
    )

    assert lease_id == "lease-1"
    assert "INSERT INTO ai_provider_call_lease" in session.statements[0]
    assert "'agent-runtime-sync'" in session.statements[0]
    assert "UPDATE ai_provider_call_lease" in session.statements[1]
    assert "expires_at = now() + interval '5 minutes'" in session.statements[1]
    assert "completed_at = CASE" in session.statements[2]
    assert session.params[0] == {
        "tenant_id": "tenant-1",
        "run_id": "run-1",
        "agent_run_id": "agent-run-1",
        "step_id": "step-1",
        "model_profile_id": "profile-1",
        "provider_type": "openai",
        "metadata": '{"task": "agent.planner"}',
    }


@pytest.mark.asyncio
async def test_agent_repository_queue_state_machine_methods_match_worker_semantics() -> None:
    session = FakeSession(
        [
            FakeResult([_agent_queue_row(status="claimed", attempt_count=2)]),
            FakeResult([_agent_queue_row(status="claimed")]),
            FakeResult(
                [
                    _agent_queue_row(
                        status="succeeded",
                        completed_at="2026-06-27T00:02:00+00:00",
                    )
                ]
            ),
            FakeResult([_agent_queue_row(status="queued", locked_by=None)]),
            FakeResult(
                [
                    _agent_queue_row(
                        status="cancelled",
                        completed_at="2026-06-27T00:03:00+00:00",
                    )
                ]
            ),
            FakeResult([_agent_queue_row(status="queued", locked_by=None)]),
        ]
    )
    repository = AgentRepository(cast(AsyncSession, session))

    claimed = await repository.claim_agent_queue_runs(
        queue="agent",
        worker_id="worker-1",
        batch_size=2,
    )
    heartbeat = await repository.heartbeat_agent_queue_run(
        queue_id="queue-1",
        worker_id="worker-1",
    )
    completed = await repository.complete_agent_queue_run(
        queue_id="queue-1",
        worker_id="worker-1",
        payload={"final_answer": "done"},
    )
    failed_retry = await repository.fail_agent_queue_run(
        queue_id="queue-1",
        worker_id="worker-1",
        error_message="temporary provider error",
        retry_after_seconds=30,
        payload={"retry": True},
    )
    cancelled = await repository.cancel_agent_queue_run(
        queue_id="queue-1",
        worker_id="worker-1",
        reason="cancel requested",
    )
    recovered = await repository.recover_stale_agent_queue_runs(
        queue="agent",
        stale_after_seconds=300,
    )

    assert claimed[0].status == "claimed"
    assert heartbeat is not None and heartbeat.locked_by == "worker-1"
    assert completed is not None and completed.status == "succeeded"
    assert failed_retry is not None and failed_retry.status == "queued"
    assert cancelled is not None and cancelled.status == "cancelled"
    assert recovered[0].status == "queued"
    assert "FOR UPDATE SKIP LOCKED" in session.statements[0]
    assert "status IN ('queued', 'requeue_requested')" in session.statements[0]
    assert "status IN ('claimed', 'running')" in session.statements[1]
    assert "status = 'succeeded'" in session.statements[2]
    assert "attempt_count < max_attempts" in session.statements[3]
    assert "interval '1 second'" in session.statements[3]
    assert "status = 'cancelled'" in session.statements[4]
    assert "recovered_stale_lease" in session.statements[5]
    assert session.params[0] == {"queue": "agent", "worker_id": "worker-1", "batch_size": 2}
    assert session.params[3] == {
        "queue_id": "queue-1",
        "worker_id": "worker-1",
        "error_message": "temporary provider error",
        "retry_after_seconds": 30,
        "payload": '{"retry": true}',
    }


@pytest.mark.asyncio
async def test_agent_queue_application_records_outbox_and_terminal_updates() -> None:
    repository = FakeAgentQueueRepository()
    service = AgentQueueApplicationService(cast(AgentRepository, repository))

    claimed = await service.claim_batch(queue="agent", worker_id="worker-1", batch_size=500)
    completed = await service.complete(
        queue_id="queue-1",
        worker_id="worker-1",
        payload={"final_answer": "done"},
    )
    failed = await service.fail(
        queue_id="queue-2",
        worker_id="worker-1",
        error_message="provider failed permanently",
        retry_after_seconds=7200,
        payload={"provider": "fake"},
    )
    cancelled = await service.cancel(
        queue_id="queue-3",
        worker_id="worker-1",
        reason="requested_by_user",
    )
    recovered = await service.recover_stale_leases(queue="agent", stale_after_seconds=100000)

    assert claimed[0].id == "queue-1"
    assert completed.status == "succeeded"
    assert failed.status == "failed"
    assert cancelled.status == "cancelled"
    assert recovered[0].status == "queued"
    assert repository.claim_batch_size == 100
    assert repository.fail_retry_after_seconds == 3600
    assert repository.recover_stale_after_seconds == 86_400
    assert repository.finished_runs == [("agent-run-1", "run-1", "tenant-1", "done")]
    assert repository.failed_runs == [
        ("agent-run-2", "run-2", "tenant-1", "provider failed permanently")
    ]
    assert [event[3] for event in repository.outbox_events] == [
        "agent.queue.claimed",
        "agent.queue.completed",
        "agent.queue.failed",
        "agent.queue.cancelled",
        "agent.queue.lease_recovered",
    ]


@pytest.mark.asyncio
async def test_audit_repository_lists_events_with_tenant_guard_and_filters() -> None:
    session = FakeSession(
        [
            FakeResult(
                [
                    {
                        "id": "event-1",
                        "tenant_id": "tenant-1",
                        "actor_user_id": "user-1",
                        "actor_type": "user",
                        "action": "ai.audit.mock",
                        "resource_type": "ai_run",
                        "resource_id": "run-1",
                        "outcome": "success",
                        "request_id": "req-1",
                        "trace_id": "trace-1",
                        "metadata": {"source": "test"},
                        "created_at": "2026-06-26T00:00:00+00:00",
                    }
                ]
            )
        ]
    )

    events = await AuditRepository(cast(AsyncSession, session), "tenant-1").list_events(
        action="ai.audit.mock",
        resource_type="ai_run",
        outcome="success",
        limit=500,
        offset=-1,
    )

    assert events[0].id == "event-1"
    assert "FROM sys_audit_log" in session.statements[0]
    assert "tenant_id = CAST(:tenant_id AS uuid)" in session.statements[0]
    assert session.params[0] == {
        "tenant_id": "tenant-1",
        "action": "ai.audit.mock",
        "resource_type": "ai_run",
        "resource_id": None,
        "outcome": "success",
        "limit": 200,
        "offset": 0,
    }


@pytest.mark.asyncio
async def test_permission_repository_checks_role_permission_from_db() -> None:
    session = FakeSession([FakeResult(scalar=True)])

    result = await PermissionRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).check_permission("user-1", "ai:dashboard:view")

    assert result.allowed
    assert "FROM sys_tenant_user tenant_user" in session.statements[0]
    assert "JOIN sys_tenant_role tenant_role" in session.statements[0]
    assert session.params[0] == {
        "tenant_id": "tenant-1",
        "user_id": "user-1",
        "permission_code": "ai:dashboard:view",
    }


@pytest.mark.asyncio
async def test_permission_repository_checks_resource_acl_with_inheritance() -> None:
    session = FakeSession([FakeResult(scalar="allow")])

    result = await PermissionRepository(
        cast(AsyncSession, session),
        "tenant-1",
    ).check_resource(
        "user-1",
        ResourcePermissionRequest(
            tenant_id="tenant-1",
            resource_type="ai_dataset",
            resource_id="dataset-1",
            permission="read",
        ),
    )

    assert result.allowed
    assert "WITH RECURSIVE user_roles AS" in session.statements[0]
    assert "JOIN sys_resource_permission parent_link" in session.statements[0]
    assert session.params[0] == {
        "tenant_id": "tenant-1",
        "user_id": "user-1",
        "resource_type": "ai_dataset",
        "resource_id": "dataset-1",
        "permissions": ["read", "manage"],
    }


def test_permission_candidates_allow_manage_to_read() -> None:
    assert permission_candidates("read") == ["read", "manage"]
    assert permission_candidates("manage") == ["manage"]


def _agent_run_row() -> dict[str, object]:
    return {
        "id": "agent-run-1",
        "tenant_id": "tenant-1",
        "agent_id": "agent-1",
        "run_id": "run-1",
        "status": "succeeded",
        "intent": "answer-customer",
        "input": {"text": "hello"},
        "output": {"answer": "ok"},
        "current_step": 1,
        "final_answer": "ok",
        "pending_action": {},
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
        "finished_at": "2026-06-27T00:00:01+00:00",
    }


def _agent_trace_row() -> dict[str, object]:
    return {
        "tenant_id": "tenant-1",
        "id": "trace-1",
        "agent_run_id": "agent-run-1",
        "run_id": "run-1",
        "step_id": None,
        "sequence_no": 1,
        "event_type": "agent.run.started",
        "payload": {"intent": "answer-customer"},
        "created_at": "2026-06-27T00:00:00+00:00",
    }


def _approval_queue_row() -> dict[str, object]:
    return {
        "id": "pause-1",
        "tenant_id": "tenant-1",
        "agent_id": "agent-1",
        "agent_code": "training_agent",
        "agent_name": "Training Agent",
        "run_id": "run-1",
        "agent_run_id": "agent-run-1",
        "status": "waiting_approval",
        "intent": "tool_call",
        "pending_action": {"tool_code": "feishu_notify", "step_id": "step-1"},
        "pause_id": "pause-1",
        "step_id": "step-1",
        "pause_reason": "approval_required",
        "requested_input_schema": {"required": ["approved"]},
        "expires_at": "2026-06-28T00:00:00+00:00",
        "requested_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:01+00:00",
    }


def _agent_queue_row(
    status: str = "claimed",
    locked_by: Optional[str] = "worker-1",
    attempt_count: int = 1,
    completed_at: Optional[str] = None,
) -> dict[str, object]:
    return {
        "id": "queue-1",
        "tenant_id": "tenant-1",
        "agent_run_id": "agent-run-1",
        "run_id": "run-1",
        "queue": "agent",
        "status": status,
        "priority": 100,
        "attempt_count": attempt_count,
        "max_attempts": 3,
        "locked_by": locked_by,
        "locked_at": "2026-06-27T00:00:00+00:00" if locked_by else None,
        "heartbeat_at": "2026-06-27T00:01:00+00:00",
        "completed_at": completed_at,
        "error_message": None,
        "payload": {"worker_id": locked_by} if locked_by else {},
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:01:00+00:00",
    }


def _empty_results(count: int) -> list[FakeResult]:
    return [FakeResult() for _ in range(count)]


class FakeProductionRepository:
    async def security_policies(self) -> list[dict[str, Any]]:
        return [
            {"policy_type": f"policy-{index}", "name": "Private egress", "enabled": True}
            for index in range(10)
        ]

    async def observability_rules(self) -> list[dict[str, Any]]:
        return [{"metric_name": "run_error_rate", "severity": "critical", "enabled": True}] + [
            {"metric_name": f"metric-{index}", "severity": "critical", "enabled": True}
            for index in range(6)
        ]

    async def backup_policies(self) -> list[dict[str, Any]]:
        return [
            {"target": "postgres", "status": "configured"},
            {"target": "object", "status": "configured"},
        ]

    async def restore_drills(self) -> list[dict[str, Any]]:
        return [{"target": "postgres"}, {"target": "object"}]

    async def soak_runs(self) -> list[dict[str, Any]]:
        return [
            {
                "status": "passed",
                "required_duration_seconds": 604800,
                "observed_duration_seconds": 604800,
            }
        ]

    async def model_circuit_breakers(self) -> list[dict[str, Any]]:
        return []

    async def model_ops_alerts(self) -> list[dict[str, Any]]:
        return []

    async def alert_deliveries(self) -> list[dict[str, Any]]:
        return []

    async def rollout_policies(self) -> list[dict[str, Any]]:
        return [{"id": "rollout-1"}]

    async def retention_policies(self) -> list[dict[str, Any]]:
        return [{"resource_type": f"resource-{index}", "enabled": True} for index in range(6)]

    async def deployment_profiles(self) -> list[dict[str, Any]]:
        return [{"code": f"profile-{index}"} for index in range(3)]

    async def performance_baselines(self) -> list[dict[str, Any]]:
        return [{"scenario": f"scenario-{index}"} for index in range(8)]

    async def readiness_counters(self) -> ProductionReadinessCounters:
        return ProductionReadinessCounters(
            active_model_routes=2,
            model_circuit_breaker_count=2,
            open_model_circuit_breakers=0,
            open_critical_model_ops_alerts=0,
            failed_alert_deliveries=0,
            overdue_alert_deliveries=0,
            paused_rollouts=0,
            rollback_required_rollouts=0,
        )

    async def policy_violation_counts(self) -> ProductionPolicyViolationCounts:
        return ProductionPolicyViolationCounts(
            public_links_without_expiry=0,
            api_keys_without_scope=0,
            high_risk_without_manual_approval=0,
            public_model_without_approval=0,
            private_route_with_public_fallback=0,
            webhooks_without_secret=0,
        )


class FakePolicyViolationProductionRepository(FakeProductionRepository):
    async def policy_violation_counts(self) -> ProductionPolicyViolationCounts:
        return ProductionPolicyViolationCounts(
            public_links_without_expiry=1,
            api_keys_without_scope=0,
            high_risk_without_manual_approval=0,
            public_model_without_approval=0,
            private_route_with_public_fallback=0,
            webhooks_without_secret=0,
        )


class FakeMetricsRepository:
    async def metrics_snapshot(self) -> ProductionMetricsSnapshot:
        return ProductionMetricsSnapshot(
            run_count=7,
            failed_runs=2,
            tool_calls=3,
            eval_runs=4,
            queued_jobs=5,
            parser_jobs=6,
            model_usage=8,
            active_model_routes=9,
            open_model_breakers=1,
            open_model_alerts=2,
            critical_model_alerts=1,
            failed_alert_deliveries=3,
            active_rollouts=4,
            paused_rollouts=1,
            run_error_rate=0.25,
            model_cost_daily=12.5,
        )

    async def performance_metric_rows(self) -> list[PerformanceMetricRow]:
        return [
            PerformanceMetricRow(
                scenario='agent "chat"',
                target_p95_ms=1500,
                last_p95_ms=980.5,
            )
        ]


class FakeAgentRepository:
    async def list_provider_call_leases(self) -> list[ProviderCallLeaseSummary]:
        return [
            ProviderCallLeaseSummary(
                id="lease-1",
                tenant_id="tenant-1",
                run_id="run-1",
                agent_run_id=None,
                step_id=None,
                model_profile_id=None,
                provider_type="openai",
                provider_request_id=None,
                lease_owner="agent-runtime-sync",
                status="active",
                heartbeat_at="2026-06-26T00:00:00+00:00",
                expires_at="2026-06-26T00:05:00+00:00",
                cancel_requested_at=None,
                completed_at=None,
                error_message=None,
                metadata={
                    "route": "agent.default",
                    "prompt": "do not expose",
                    "nested": {"api_key": "secret-value"},
                },
                created_at="2026-06-26T00:00:00+00:00",
                updated_at="2026-06-26T00:00:00+00:00",
            )
        ]

    async def expire_stale_provider_call_leases(self) -> int:
        return 2

    async def request_provider_call_lease_cancel(self, _lease_id: str) -> str:
        return "lease-1"

    async def provider_call_lease_by_id(self, lease_id: str) -> ProviderCallLeaseSummary:
        return (await self.list_provider_call_leases())[0].model_copy(update={"id": lease_id})


class FakeAgentQueueRepository:
    def __init__(self) -> None:
        self.claim_batch_size: Optional[int] = None
        self.fail_retry_after_seconds: Optional[int] = None
        self.recover_stale_after_seconds: Optional[int] = None
        self.outbox_events: list[tuple[str, str, str, str, dict[str, Any]]] = []
        self.finished_runs: list[tuple[str, str, str, str]] = []
        self.failed_runs: list[tuple[str, str, str, str]] = []

    async def claim_agent_queue_runs(
        self,
        *,
        queue: str,
        worker_id: str,
        batch_size: int,
    ) -> list[AgentQueueRun]:
        self.claim_batch_size = batch_size
        return [
            _agent_queue_model(
                id="queue-1",
                agent_run_id="agent-run-1",
                run_id="run-1",
                status="claimed",
                locked_by=worker_id,
                queue=queue,
            )
        ]

    async def heartbeat_agent_queue_run(
        self,
        *,
        queue_id: str,
        worker_id: str,
    ) -> AgentQueueRun:
        return _agent_queue_model(id=queue_id, locked_by=worker_id)

    async def complete_agent_queue_run(
        self,
        *,
        queue_id: str,
        worker_id: str,
        payload: dict[str, Any],
    ) -> AgentQueueRun:
        return _agent_queue_model(
            id=queue_id,
            agent_run_id="agent-run-1",
            run_id="run-1",
            status="succeeded",
            locked_by=worker_id,
            payload=payload,
        )

    async def fail_agent_queue_run(
        self,
        *,
        queue_id: str,
        worker_id: str,
        error_message: str,
        retry_after_seconds: int,
        payload: dict[str, Any],
    ) -> AgentQueueRun:
        self.fail_retry_after_seconds = retry_after_seconds
        return _agent_queue_model(
            id=queue_id,
            agent_run_id="agent-run-2",
            run_id="run-2",
            status="failed",
            locked_by=worker_id,
            payload={**payload, "error_message": error_message},
        )

    async def cancel_agent_queue_run(
        self,
        *,
        queue_id: str,
        worker_id: str,
        reason: str,
    ) -> AgentQueueRun:
        return _agent_queue_model(
            id=queue_id,
            agent_run_id="agent-run-3",
            run_id="run-3",
            status="cancelled",
            locked_by=worker_id,
            payload={"reason": reason},
        )

    async def recover_stale_agent_queue_runs(
        self,
        *,
        queue: str,
        stale_after_seconds: int,
    ) -> list[AgentQueueRun]:
        self.recover_stale_after_seconds = stale_after_seconds
        return [
            _agent_queue_model(
                id="queue-4",
                agent_run_id="agent-run-4",
                run_id="run-4",
                status="queued",
                locked_by=None,
                queue=queue,
            )
        ]

    async def finish_agent_run(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        final_answer: str,
        tenant_id: str,
    ) -> None:
        self.finished_runs.append((agent_run_id, run_id, tenant_id, final_answer))

    async def fail_agent_run_records(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        error_message: str,
        tenant_id: str,
    ) -> None:
        self.failed_runs.append((agent_run_id, run_id, tenant_id, error_message))

    async def append_queue_outbox(
        self,
        *,
        tenant_id: str,
        agent_run_id: str,
        run_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        self.outbox_events.append((tenant_id, agent_run_id, run_id, event_type, payload))


def _agent_queue_model(
    *,
    id: str,
    agent_run_id: str = "agent-run-1",
    run_id: str = "run-1",
    status: str = "claimed",
    locked_by: Optional[str] = "worker-1",
    queue: str = "agent",
    payload: Optional[dict[str, Any]] = None,
) -> AgentQueueRun:
    return AgentQueueRun(
        id=id,
        tenant_id="tenant-1",
        agent_run_id=agent_run_id,
        run_id=run_id,
        queue=queue,
        status=status,
        priority=100,
        attempt_count=1,
        max_attempts=3,
        locked_by=locked_by,
        locked_at="2026-06-27T00:00:00+00:00" if locked_by else None,
        heartbeat_at="2026-06-27T00:01:00+00:00",
        completed_at="2026-06-27T00:02:00+00:00"
        if status in {"succeeded", "failed", "cancelled"}
        else None,
        error_message=None,
        payload=payload or {},
        created_at="2026-06-27T00:00:00+00:00",
        updated_at="2026-06-27T00:01:00+00:00",
    )


def _knowledge_uploaded_document_row() -> dict[str, Any]:
    return {
        "id": "document-1",
        "tenant_id": "tenant-1",
        "dataset_id": "dataset-1",
        "title": "Handbook",
        "status": "uploaded",
    }


def _knowledge_uploaded_asset_row() -> dict[str, Any]:
    return {
        "id": "asset-1",
        "tenant_id": "tenant-1",
        "document_id": "document-1",
        "asset_type": "source",
        "storage_uri": "file:///tmp/handbook.md",
        "mime_type": "text/markdown",
        "size_bytes": 128,
    }


def _knowledge_uploaded_parse_job_row() -> dict[str, Any]:
    return {
        "id": "parse-job-1",
        "tenant_id": "tenant-1",
        "document_id": "document-1",
        "status": "queued",
        "parser_type": "auto",
    }


def _eval_dataset_row() -> dict[str, Any]:
    return {
        "id": "dataset-1",
        "tenant_id": "tenant-1",
        "code": "training_smoke",
        "name": "Training Smoke",
        "description": "M5 eval smoke",
        "case_count": 20,
        "run_count": 1,
        "latest_run_status": "succeeded",
        "created_at": "2026-06-27T00:00:00+00:00",
        "updated_at": "2026-06-27T00:00:00+00:00",
    }


def _eval_case_row() -> dict[str, Any]:
    return {
        "id": "case-1",
        "eval_dataset_id": "dataset-1",
        "case_type": "intent",
        "input": {"input": "generate quiz"},
        "expected": {"intent": "quiz_generation"},
        "metadata": {},
        "review_status": "pending",
        "reviewed_by": None,
        "reviewed_at": None,
        "review_note": None,
        "created_at": "2026-06-27T00:00:00+00:00",
    }


def _eval_run_row() -> dict[str, Any]:
    return {
        "id": "run-1",
        "tenant_id": "tenant-1",
        "eval_dataset_id": "dataset-1",
        "dataset_code": "training_smoke",
        "status": "succeeded",
        "summary": {"average_score": 1.0},
        "created_by": "user-1",
        "result_count": 1,
        "passed_count": 1,
        "failed_count": 0,
        "created_at": "2026-06-27T00:00:00+00:00",
        "finished_at": "2026-06-27T00:00:01+00:00",
    }


def _eval_result_row() -> dict[str, Any]:
    return {
        "id": "result-1",
        "eval_run_id": "run-1",
        "eval_case_id": "case-1",
        "case_type": "intent",
        "status": "passed",
        "metrics": {"score": 1.0},
        "output": {"predicted_intent": "quiz_generation"},
        "error_message": None,
        "created_at": "2026-06-27T00:00:00+00:00",
    }


@pytest.mark.asyncio
async def test_production_readiness_report_consumes_repository_read_model() -> None:
    report = await production_readiness_report(
        Settings(env="test", database_url=None),
        DatabaseReadiness(status="ready", detail="ok"),
        SchemaReadiness.from_missing_tables([]),
        cast(ProductionRepository, FakeProductionRepository()),
    )

    assert report.security_policies[0]["name"] == "Private egress"
    assert report.observability_rules[0]["metric_name"] == "run_error_rate"
    check_names = {check.name for check in report.checks}
    assert {
        "security_policies",
        "model_route_circuit_breaker_coverage",
        "public_links_have_ttl",
        "rollouts_requiring_rollback",
    } <= check_names


@pytest.mark.asyncio
async def test_production_readiness_report_blocks_on_database_policy_violations() -> None:
    report = await production_readiness_report(
        Settings(env="test", database_url=None),
        DatabaseReadiness(status="ready", detail="ok"),
        SchemaReadiness.from_missing_tables([]),
        cast(ProductionRepository, FakePolicyViolationProductionRepository()),
    )

    checks = {check.name: check for check in report.checks}
    assert report.status == "blocked"
    assert checks["public_links_have_ttl"].status == "failed"
    assert checks["public_links_have_ttl"].detail == "1 active public links without expires_at"


@pytest.mark.asyncio
async def test_metrics_text_consumes_repository_snapshot_and_performance_rows() -> None:
    body = await metrics_text(
        Settings(env="test", database_url=None),
        "tenant-1",
        cast(ProductionRepository, FakeMetricsRepository()),
    )

    assert 'pivot_ai_runs_total{tenant_id="tenant-1"} 7' in body
    assert 'pivot_ai_runs_failed_total{tenant_id="tenant-1"} 2' in body
    assert 'pivot_model_cost_daily_usd{tenant_id="tenant-1"} 12.5' in body
    assert 'pivot_rollout_policies_paused_total{tenant_id="tenant-1"} 1' in body
    assert (
        'pivot_performance_baseline_last_p95_ms{tenant_id="tenant-1",'
        'scenario="agent \\"chat\\""} 980.5'
    ) in body


@pytest.mark.asyncio
async def test_agent_application_redacts_provider_lease_sensitive_metadata() -> None:
    leases = await AgentApplicationService(
        cast(AgentRepository, FakeAgentRepository())
    ).list_provider_call_leases()

    assert leases[0].metadata["route"] == "agent.default"
    assert leases[0].metadata["prompt"] == "[redacted]"
    assert leases[0].metadata["nested"] == {"api_key": "[redacted]"}
