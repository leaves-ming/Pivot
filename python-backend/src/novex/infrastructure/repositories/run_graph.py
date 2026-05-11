from __future__ import annotations

import json
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.run_graph import (
    EvalCaptureSummary,
    RunEventRecord,
    RunRecord,
    RunStepRecord,
    RunSummary,
    TraceBundleDetail,
    TraceBundleSummary,
    TraceReplaySummary,
)
from pivot.infrastructure.repositories.base import Repository


class RunGraphRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def list_recent_runs(self) -> list[RunSummary]:
        result = await self.session.execute(
            text(
                """
                SELECT id::text AS id, run_type, status, trace_id
                FROM ai_run
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                ORDER BY created_at DESC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        return [RunSummary.model_validate(dict(row)) for row in result.mappings().all()]

    async def find_run(self, run_id: str) -> Optional[RunRecord]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    run_type,
                    status,
                    trace_id
                FROM ai_run
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:run_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "run_id": run_id},
        )
        row = result.mappings().first()
        if row is None:
            return None
        self.require_tenant_guard().assert_row(row)
        run: RunRecord = RunRecord.model_validate(dict(row))
        return run

    async def list_run_steps(self, run_id: str) -> list[RunStepRecord]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    step.id::text AS id,
                    step.run_id::text AS run_id,
                    step.parent_step_id::text AS parent_step_id,
                    step.step_type,
                    step.status
                FROM ai_run_step step
                JOIN ai_run run ON run.id = step.run_id
                WHERE run.tenant_id = CAST(:tenant_id AS uuid)
                  AND step.run_id = CAST(:run_id AS uuid)
                ORDER BY step.created_at ASC
                """
            ),
            {**self.tenant_bindings, "run_id": run_id},
        )
        return [RunStepRecord.model_validate(dict(row)) for row in result.mappings().all()]

    async def list_run_events(self, run_id: str) -> list[RunEventRecord]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    event.id::text AS id,
                    event.run_id::text AS run_id,
                    event.step_id::text AS step_id,
                    event.sequence_no,
                    event.event_type
                FROM ai_run_event event
                JOIN ai_run run ON run.id = event.run_id
                WHERE run.tenant_id = CAST(:tenant_id AS uuid)
                  AND event.run_id = CAST(:run_id AS uuid)
                ORDER BY event.sequence_no ASC
                """
            ),
            {**self.tenant_bindings, "run_id": run_id},
        )
        return [RunEventRecord.model_validate(dict(row)) for row in result.mappings().all()]

    async def create_run(
        self,
        *,
        user_id: str,
        run_type: str,
        status: str,
        trace_id: str,
    ) -> RunRecord:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_run (
                    tenant_id,
                    run_type,
                    status,
                    source_type,
                    created_by,
                    budget_policy,
                    trace_id
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :run_type,
                    :status,
                    'mock',
                    CAST(:user_id AS uuid),
                    '{}'::jsonb,
                    :trace_id
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    run_type,
                    status,
                    trace_id
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "run_type": run_type,
                "status": status,
                "trace_id": trace_id,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        run: RunRecord = RunRecord.model_validate(dict(row))
        return run

    async def append_step(
        self,
        *,
        run_id: str,
        parent_step_id: Optional[str],
        step_type: str,
        status: str,
    ) -> RunStepRecord:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_run_step (
                    run_id,
                    parent_step_id,
                    step_type,
                    status,
                    input_ref,
                    started_at
                )
                VALUES (
                    CAST(:run_id AS uuid),
                    CAST(:parent_step_id AS uuid),
                    :step_type,
                    :status,
                    'mock://input/run-graph',
                    now()
                )
                RETURNING
                    id::text AS id,
                    run_id::text AS run_id,
                    parent_step_id::text AS parent_step_id,
                    step_type,
                    status
                """
            ),
            {
                "run_id": run_id,
                "parent_step_id": parent_step_id,
                "step_type": step_type,
                "status": status,
            },
        )
        step: RunStepRecord = RunStepRecord.model_validate(dict(result.mappings().one()))
        return step

    async def finish_step(self, step_id: str, status: str) -> RunStepRecord:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_run_step
                SET status = :status,
                    output_ref = 'mock://output/run-graph',
                    latency_ms = 12,
                    finished_at = now()
                WHERE id = CAST(:step_id AS uuid)
                RETURNING
                    id::text AS id,
                    run_id::text AS run_id,
                    parent_step_id::text AS parent_step_id,
                    step_type,
                    status
                """
            ),
            {"step_id": step_id, "status": status},
        )
        step: RunStepRecord = RunStepRecord.model_validate(dict(result.mappings().one()))
        return step

    async def append_event(
        self,
        *,
        run_id: str,
        step_id: Optional[str],
        event_type: str,
        message: str,
    ) -> RunEventRecord:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_run_event (
                    run_id,
                    step_id,
                    event_type,
                    sequence_no,
                    payload
                )
                VALUES (
                    CAST(:run_id AS uuid),
                    CAST(:step_id AS uuid),
                    :event_type,
                    (
                        SELECT COALESCE(MAX(sequence_no), 0)::bigint + 1
                        FROM ai_run_event
                        WHERE run_id = CAST(:run_id AS uuid)
                    ),
                    jsonb_build_object('message', :message)
                )
                RETURNING
                    id::text AS id,
                    run_id::text AS run_id,
                    step_id::text AS step_id,
                    sequence_no,
                    event_type
                """
            ),
            {
                "run_id": run_id,
                "step_id": step_id,
                "event_type": event_type,
                "message": message,
            },
        )
        event: RunEventRecord = RunEventRecord.model_validate(dict(result.mappings().one()))
        return event

    async def transition_run_status(
        self,
        *,
        run_id: str,
        from_status: str,
        to_status: str,
    ) -> RunRecord:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_run
                SET status = :to_status,
                    started_at = CASE
                        WHEN :to_status = 'running' THEN COALESCE(started_at, now())
                        ELSE started_at
                    END,
                    finished_at = CASE
                        WHEN :to_status IN ('succeeded', 'failed', 'cancelled') THEN now()
                        ELSE finished_at
                    END,
                    updated_at = now()
                WHERE id = CAST(:run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                  AND status = :from_status
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    run_type,
                    status,
                    trace_id
                """
            ),
            {
                **self.tenant_bindings,
                "run_id": run_id,
                "from_status": from_status,
                "to_status": to_status,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        run: RunRecord = RunRecord.model_validate(dict(row))
        return run

    async def list_trace_bundles(self) -> list[TraceBundleSummary]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    run_id::text AS run_id,
                    trace_id,
                    bundle_type,
                    status,
                    summary,
                    captured_at::text AS captured_at,
                    updated_at::text AS updated_at
                FROM ai_trace_bundle
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                ORDER BY captured_at DESC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        guard = self.require_tenant_guard()
        rows = result.mappings().all()
        for row in rows:
            guard.assert_row(row)
        return [TraceBundleSummary.model_validate(dict(row)) for row in rows]

    async def upsert_trace_bundle(
        self,
        *,
        run_id: str,
        trace_id: str,
        summary: dict[str, Any],
        graph: dict[str, Any],
        user_id: str,
    ) -> TraceBundleDetail:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_trace_bundle (
                    tenant_id,
                    run_id,
                    trace_id,
                    bundle_type,
                    status,
                    summary,
                    graph,
                    retention_policy,
                    captured_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:run_id AS uuid),
                    :trace_id,
                    'run_graph',
                    'captured',
                    CAST(:summary AS jsonb),
                    CAST(:graph AS jsonb),
                    jsonb_build_object('class', 'production_trace', 'retain_days', 30),
                    CAST(:user_id AS uuid)
                )
                ON CONFLICT (tenant_id, run_id, bundle_type)
                DO UPDATE SET
                    trace_id = EXCLUDED.trace_id,
                    status = EXCLUDED.status,
                    summary = EXCLUDED.summary,
                    graph = EXCLUDED.graph,
                    retention_policy = EXCLUDED.retention_policy,
                    captured_by = EXCLUDED.captured_by,
                    captured_at = now(),
                    updated_at = now()
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    run_id::text AS run_id,
                    trace_id,
                    bundle_type,
                    status,
                    summary,
                    graph,
                    retention_policy,
                    captured_by::text AS captured_by,
                    captured_at::text AS captured_at,
                    updated_at::text AS updated_at
                """
            ),
            {
                **self.tenant_bindings,
                "run_id": run_id,
                "trace_id": trace_id,
                "summary": json.dumps(summary),
                "graph": json.dumps(graph),
                "user_id": user_id,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        bundle: TraceBundleDetail = TraceBundleDetail.model_validate(dict(row))
        return bundle

    async def get_trace_bundle(self, bundle_id: str) -> Optional[TraceBundleDetail]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    run_id::text AS run_id,
                    trace_id,
                    bundle_type,
                    status,
                    summary,
                    graph,
                    retention_policy,
                    captured_by::text AS captured_by,
                    captured_at::text AS captured_at,
                    updated_at::text AS updated_at
                FROM ai_trace_bundle
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:bundle_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "bundle_id": bundle_id},
        )
        row = result.mappings().first()
        if row is None:
            return None
        self.require_tenant_guard().assert_row(row)
        bundle: TraceBundleDetail = TraceBundleDetail.model_validate(dict(row))
        return bundle

    async def insert_trace_replay(
        self,
        *,
        bundle_id: str,
        source_run_id: str,
        config: dict[str, Any],
        result: dict[str, Any],
        user_id: str,
    ) -> TraceReplaySummary:
        query_result = await self.session.execute(
            text(
                """
                INSERT INTO ai_trace_replay (
                    tenant_id,
                    trace_bundle_id,
                    source_run_id,
                    status,
                    config,
                    result,
                    requested_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:bundle_id AS uuid),
                    CAST(:source_run_id AS uuid),
                    'planned',
                    CAST(:config AS jsonb),
                    CAST(:result AS jsonb),
                    CAST(:user_id AS uuid)
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    trace_bundle_id::text AS trace_bundle_id,
                    source_run_id::text AS source_run_id,
                    replay_run_id::text AS replay_run_id,
                    status,
                    config,
                    result,
                    requested_by::text AS requested_by,
                    started_at::text AS started_at,
                    finished_at::text AS finished_at,
                    created_at::text AS created_at,
                    updated_at::text AS updated_at
                """
            ),
            {
                **self.tenant_bindings,
                "bundle_id": bundle_id,
                "source_run_id": source_run_id,
                "config": json.dumps(config),
                "result": json.dumps(result),
                "user_id": user_id,
            },
        )
        row = query_result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        replay: TraceReplaySummary = TraceReplaySummary.model_validate(dict(row))
        return replay

    async def insert_eval_capture(
        self,
        *,
        bundle_id: str,
        eval_dataset_id: Optional[str],
        eval_case_id: Optional[str],
        eval_run_id: Optional[str],
        capture_type: str,
        input: dict[str, Any],
        expected: dict[str, Any],
        metadata: dict[str, Any],
        user_id: str,
    ) -> EvalCaptureSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_eval_capture (
                    tenant_id,
                    trace_bundle_id,
                    eval_dataset_id,
                    eval_case_id,
                    eval_run_id,
                    capture_type,
                    status,
                    input,
                    expected,
                    metadata,
                    created_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:bundle_id AS uuid),
                    CAST(:eval_dataset_id AS uuid),
                    CAST(:eval_case_id AS uuid),
                    CAST(:eval_run_id AS uuid),
                    :capture_type,
                    'draft',
                    CAST(:input AS jsonb),
                    CAST(:expected AS jsonb),
                    CAST(:metadata AS jsonb),
                    CAST(:user_id AS uuid)
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    trace_bundle_id::text AS trace_bundle_id,
                    eval_dataset_id::text AS eval_dataset_id,
                    eval_case_id::text AS eval_case_id,
                    eval_run_id::text AS eval_run_id,
                    capture_type,
                    status,
                    input,
                    expected,
                    metadata,
                    created_by::text AS created_by,
                    applied_at::text AS applied_at,
                    created_at::text AS created_at,
                    updated_at::text AS updated_at
                """
            ),
            {
                **self.tenant_bindings,
                "bundle_id": bundle_id,
                "eval_dataset_id": eval_dataset_id,
                "eval_case_id": eval_case_id,
                "eval_run_id": eval_run_id,
                "capture_type": capture_type,
                "input": json.dumps(input),
                "expected": json.dumps(expected),
                "metadata": json.dumps(metadata),
                "user_id": user_id,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        capture: EvalCaptureSummary = EvalCaptureSummary.model_validate(dict(row))
        return capture

    async def eval_dataset_exists(self, dataset_id: str) -> bool:
        result = await self.session.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM ai_eval_dataset
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND id = CAST(:dataset_id AS uuid)
                )
                """
            ),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        return bool(result.scalar_one_or_none())

    async def eval_case_exists(
        self,
        case_id: str,
        dataset_id: Optional[str],
    ) -> bool:
        result = await self.session.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM ai_eval_case eval_case
                    JOIN ai_eval_dataset dataset
                        ON dataset.id = eval_case.eval_dataset_id
                    WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
                      AND eval_case.id = CAST(:case_id AS uuid)
                      AND (
                          CAST(:dataset_id AS uuid) IS NULL
                          OR dataset.id = CAST(:dataset_id AS uuid)
                      )
                )
                """
            ),
            {**self.tenant_bindings, "case_id": case_id, "dataset_id": dataset_id},
        )
        return bool(result.scalar_one_or_none())

    async def eval_run_exists(
        self,
        run_id: str,
        dataset_id: Optional[str],
    ) -> bool:
        result = await self.session.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM ai_eval_run
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND id = CAST(:run_id AS uuid)
                      AND (
                          CAST(:dataset_id AS uuid) IS NULL
                          OR eval_dataset_id = CAST(:dataset_id AS uuid)
                      )
                )
                """
            ),
            {**self.tenant_bindings, "run_id": run_id, "dataset_id": dataset_id},
        )
        return bool(result.scalar_one_or_none())
