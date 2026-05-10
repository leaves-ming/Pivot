from __future__ import annotations

import json
from typing import Any, Mapping, cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.eval import (
    DeletedEvalResource,
    EvalCaseSummary,
    EvalDatasetSummary,
    EvalMetricTrendPoint,
    EvalResultSummary,
    EvalRunDetail,
    EvalRunSummary,
)
from pivot.infrastructure.repositories.base import Repository, json_object


class EvalRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def list_datasets(self) -> list[EvalDatasetSummary]:
        result = await self.session.execute(text(EVAL_DATASET_SQL), self.tenant_bindings)
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        for row in rows:
            guard.assert_row(row)
        return [_dataset_from_row(row) for row in rows]

    async def dataset_by_id(self, dataset_id: str) -> EvalDatasetSummary | None:
        result = await self.session.execute(
            text(EVAL_DATASET_BY_ID_SQL),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        row = result.mappings().first()
        if row is not None:
            self.require_tenant_guard().assert_row(row)
        return _dataset_from_row(row) if row is not None else None

    async def dataset_exists(self, dataset_id: str) -> bool:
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

    async def create_dataset(
        self,
        *,
        code: str,
        name: str,
        description: str | None,
    ) -> EvalDatasetSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_eval_dataset (tenant_id, code, name, description)
                VALUES (CAST(:tenant_id AS uuid), :code, :name, :description)
                ON CONFLICT (tenant_id, code)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    updated_at = now()
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "code": code,
                "name": name,
                "description": description,
            },
        )
        dataset_id = result.scalar_one_or_none()
        if dataset_id is None:
            raise ValueError("eval dataset insert did not return id")
        dataset = await self.dataset_by_id(str(dataset_id))
        if dataset is None:
            raise ValueError("eval dataset insert returned an unreadable id")
        return dataset

    async def update_dataset(
        self,
        *,
        dataset_id: str,
        code: str | None,
        name: str | None,
        description: str | None,
    ) -> str | None:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_eval_dataset
                SET code = COALESCE(:code, code),
                    name = COALESCE(:name, name),
                    description = COALESCE(:description, description),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:dataset_id AS uuid)
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "dataset_id": dataset_id,
                "code": code,
                "name": name,
                "description": description,
            },
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def delete_dataset(self, dataset_id: str) -> DeletedEvalResource | None:
        result = await self.session.execute(
            text(
                """
                DELETE FROM ai_eval_dataset
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:dataset_id AS uuid)
                RETURNING id::text
                """
            ),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        value = result.scalar_one_or_none()
        if value is None:
            return None
        return DeletedEvalResource(id=str(value), deleted=True)

    async def list_cases(self, dataset_id: str) -> list[EvalCaseSummary]:
        result = await self.session.execute(
            text(EVAL_CASE_SQL),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        rows = result.mappings().all()
        return [_case_from_row(row) for row in rows]

    async def case_by_id(self, case_id: str) -> EvalCaseSummary | None:
        result = await self.session.execute(
            text(EVAL_CASE_BY_ID_SQL),
            {**self.tenant_bindings, "case_id": case_id},
        )
        row = result.mappings().first()
        return _case_from_row(row) if row is not None else None

    async def cases_for_run(
        self,
        dataset_id: str,
        case_ids: list[str],
    ) -> list[EvalCaseSummary]:
        if not case_ids:
            return await self.list_cases(dataset_id)

        result = await self.session.execute(
            text(EVAL_CASES_FOR_RUN_SQL),
            {
                **self.tenant_bindings,
                "dataset_id": dataset_id,
                "case_ids": case_ids,
            },
        )
        return [_case_from_row(row) for row in result.mappings().all()]

    async def create_case(
        self,
        *,
        dataset_id: str,
        case_type: str,
        input: dict[str, Any],
        expected: dict[str, Any],
        metadata: dict[str, Any],
    ) -> EvalCaseSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_eval_case (
                    eval_dataset_id,
                    case_type,
                    input,
                    expected,
                    metadata
                )
                SELECT
                    dataset.id,
                    :case_type,
                    CAST(:input AS jsonb),
                    CAST(:expected AS jsonb),
                    CAST(:metadata AS jsonb)
                FROM ai_eval_dataset dataset
                WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
                  AND dataset.id = CAST(:dataset_id AS uuid)
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "dataset_id": dataset_id,
                "case_type": case_type,
                "input": json.dumps(input),
                "expected": json.dumps(expected),
                "metadata": json.dumps(metadata),
            },
        )
        case_id = result.scalar_one_or_none()
        if case_id is None:
            raise ValueError("eval case insert did not return id")
        case = await self.case_by_id(str(case_id))
        if case is None:
            raise ValueError("eval case insert returned an unreadable id")
        return case

    async def update_case(
        self,
        *,
        case_id: str,
        case_type: str | None,
        input: dict[str, Any] | None,
        expected: dict[str, Any] | None,
        metadata: dict[str, Any] | None,
    ) -> str | None:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_eval_case eval_case
                SET case_type = COALESCE(:case_type, eval_case.case_type),
                    input = COALESCE(CAST(:input AS jsonb), eval_case.input),
                    expected = COALESCE(CAST(:expected AS jsonb), eval_case.expected),
                    metadata = COALESCE(CAST(:metadata AS jsonb), eval_case.metadata)
                FROM ai_eval_dataset dataset
                WHERE eval_case.eval_dataset_id = dataset.id
                  AND dataset.tenant_id = CAST(:tenant_id AS uuid)
                  AND eval_case.id = CAST(:case_id AS uuid)
                RETURNING eval_case.id::text
                """
            ),
            {
                **self.tenant_bindings,
                "case_id": case_id,
                "case_type": case_type,
                "input": json.dumps(input) if input is not None else None,
                "expected": json.dumps(expected) if expected is not None else None,
                "metadata": json.dumps(metadata) if metadata is not None else None,
            },
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def review_case(
        self,
        *,
        user_id: str,
        case_id: str,
        status: str,
        review_note: str | None,
    ) -> str | None:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_eval_case eval_case
                SET review_status = :status,
                    reviewed_by = CAST(:user_id AS uuid),
                    reviewed_at = now(),
                    review_note = :review_note
                FROM ai_eval_dataset dataset
                WHERE eval_case.eval_dataset_id = dataset.id
                  AND dataset.tenant_id = CAST(:tenant_id AS uuid)
                  AND eval_case.id = CAST(:case_id AS uuid)
                RETURNING eval_case.id::text
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "case_id": case_id,
                "status": status,
                "review_note": review_note,
            },
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def delete_case(self, case_id: str) -> DeletedEvalResource | None:
        result = await self.session.execute(
            text(
                """
                DELETE FROM ai_eval_case eval_case
                USING ai_eval_dataset dataset
                WHERE eval_case.eval_dataset_id = dataset.id
                  AND dataset.tenant_id = CAST(:tenant_id AS uuid)
                  AND eval_case.id = CAST(:case_id AS uuid)
                RETURNING eval_case.id::text
                """
            ),
            {**self.tenant_bindings, "case_id": case_id},
        )
        value = result.scalar_one_or_none()
        if value is None:
            return None
        return DeletedEvalResource(id=str(value), deleted=True)

    async def feedback_case_seed(self, feedback_id: str) -> Mapping[str, Any] | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    feedback.id::text AS feedback_id,
                    feedback.feedback_type,
                    feedback.comment,
                    feedback.payload,
                    rag.question,
                    COALESCE(array_to_json(rag.dataset_ids)::jsonb, '[]'::jsonb)
                        AS dataset_ids
                FROM training_feedback feedback
                LEFT JOIN ai_rag_run rag
                    ON rag.id = feedback.rag_run_id
                WHERE feedback.tenant_id = CAST(:tenant_id AS uuid)
                  AND feedback.id = CAST(:feedback_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "feedback_id": feedback_id},
        )
        row = result.mappings().first()
        return cast(Mapping[str, Any], row) if row is not None else None

    async def list_runs(self) -> list[EvalRunSummary]:
        result = await self.session.execute(text(EVAL_RUN_SQL), self.tenant_bindings)
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        for row in rows:
            guard.assert_row(row)
        return [_run_from_row(row) for row in rows]

    async def run_by_id(self, run_id: str) -> EvalRunSummary | None:
        result = await self.session.execute(
            text(EVAL_RUN_BY_ID_SQL),
            {**self.tenant_bindings, "run_id": run_id},
        )
        row = result.mappings().first()
        if row is not None:
            self.require_tenant_guard().assert_row(row)
        return _run_from_row(row) if row is not None else None

    async def results_for_run(self, run_id: str) -> list[EvalResultSummary]:
        result = await self.session.execute(
            text(EVAL_RESULT_SQL),
            {**self.tenant_bindings, "run_id": run_id},
        )
        return [_result_from_row(row) for row in result.mappings().all()]

    async def run_detail(self, run_id: str) -> EvalRunDetail | None:
        run = await self.run_by_id(run_id)
        if run is None:
            return None
        results = await self.results_for_run(run_id)
        return EvalRunDetail(run=run, results=results)

    async def metric_trends(
        self,
        dataset_id: str | None,
    ) -> list[EvalMetricTrendPoint]:
        result = await self.session.execute(
            text(EVAL_TREND_SQL),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        return [EvalMetricTrendPoint.model_validate(dict(row)) for row in result.mappings().all()]

    async def create_run(
        self,
        *,
        dataset_id: str,
        user_id: str,
        case_count: int,
        config: dict[str, Any],
        status: str = "running",
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_eval_run (
                    tenant_id,
                    eval_dataset_id,
                    status,
                    summary,
                    created_by
                )
                SELECT
                    CAST(:tenant_id AS uuid),
                    dataset.id,
                    :status,
                    jsonb_build_object(
                        'case_count',
                        CAST(:case_count AS integer),
                        'config',
                        CAST(:config AS jsonb)
                    ),
                    CAST(:user_id AS uuid)
                FROM ai_eval_dataset dataset
                WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
                  AND dataset.id = CAST(:dataset_id AS uuid)
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "dataset_id": dataset_id,
                "user_id": user_id,
                "case_count": case_count,
                "config": json.dumps(config),
                "status": status,
            },
        )
        value = result.scalar_one_or_none()
        if value is None:
            raise ValueError("eval run insert did not return id")
        return str(value)

    async def start_run(self, run_id: str) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_eval_run
                SET status = 'running',
                    summary = summary || jsonb_build_object('worker_started_at', now()),
                    finished_at = NULL
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:run_id AS uuid)
                  AND status IN ('queued', 'running')
                """
            ),
            {**self.tenant_bindings, "run_id": run_id},
        )

    async def insert_result(
        self,
        *,
        run_id: str,
        case_id: str,
        status: str,
        metrics: dict[str, Any],
        output: dict[str, Any],
        error_message: str | None,
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_eval_result (
                    eval_run_id,
                    eval_case_id,
                    status,
                    metrics,
                    output,
                    error_message
                )
                SELECT
                    run.id,
                    eval_case.id,
                    :status,
                    CAST(:metrics AS jsonb),
                    CAST(:output AS jsonb),
                    :error_message
                FROM ai_eval_run run
                JOIN ai_eval_case eval_case
                    ON eval_case.id = CAST(:case_id AS uuid)
                   AND eval_case.eval_dataset_id = run.eval_dataset_id
                WHERE run.tenant_id = CAST(:tenant_id AS uuid)
                  AND run.id = CAST(:run_id AS uuid)
                ON CONFLICT (eval_run_id, eval_case_id)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    metrics = EXCLUDED.metrics,
                    output = EXCLUDED.output,
                    error_message = EXCLUDED.error_message,
                    created_at = now()
                """
            ),
            {
                **self.tenant_bindings,
                "run_id": run_id,
                "case_id": case_id,
                "status": status,
                "metrics": json.dumps(metrics),
                "output": json.dumps(output),
                "error_message": error_message,
            },
        )

    async def finish_run(
        self,
        *,
        run_id: str,
        status: str,
        summary: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_eval_run
                SET status = :status,
                    summary = summary || CAST(:summary AS jsonb),
                    finished_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:run_id AS uuid)
                """
            ),
            {
                **self.tenant_bindings,
                "run_id": run_id,
                "status": status,
                "summary": json.dumps(summary),
            },
        )


EVAL_DATASET_SQL = """
SELECT
    dataset.id::text AS id,
    dataset.tenant_id::text AS tenant_id,
    dataset.code,
    dataset.name,
    dataset.description,
    count(DISTINCT eval_case.id)::bigint AS case_count,
    count(DISTINCT run.id)::bigint AS run_count,
    (
        SELECT latest.status
        FROM ai_eval_run latest
        WHERE latest.eval_dataset_id = dataset.id
        ORDER BY latest.created_at DESC
        LIMIT 1
    ) AS latest_run_status,
    dataset.created_at::text AS created_at,
    dataset.updated_at::text AS updated_at
FROM ai_eval_dataset dataset
LEFT JOIN ai_eval_case eval_case
    ON eval_case.eval_dataset_id = dataset.id
LEFT JOIN ai_eval_run run
    ON run.eval_dataset_id = dataset.id
WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
GROUP BY dataset.id
"""

EVAL_DATASET_BY_ID_SQL = """
SELECT
    dataset.id::text AS id,
    dataset.tenant_id::text AS tenant_id,
    dataset.code,
    dataset.name,
    dataset.description,
    count(DISTINCT eval_case.id)::bigint AS case_count,
    count(DISTINCT run.id)::bigint AS run_count,
    (
        SELECT latest.status
        FROM ai_eval_run latest
        WHERE latest.eval_dataset_id = dataset.id
        ORDER BY latest.created_at DESC
        LIMIT 1
    ) AS latest_run_status,
    dataset.created_at::text AS created_at,
    dataset.updated_at::text AS updated_at
FROM ai_eval_dataset dataset
LEFT JOIN ai_eval_case eval_case
    ON eval_case.eval_dataset_id = dataset.id
LEFT JOIN ai_eval_run run
    ON run.eval_dataset_id = dataset.id
WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
  AND dataset.id = CAST(:dataset_id AS uuid)
GROUP BY dataset.id
"""

EVAL_CASE_SQL = """
SELECT
    eval_case.id::text AS id,
    eval_case.eval_dataset_id::text AS eval_dataset_id,
    eval_case.case_type,
    eval_case.input,
    eval_case.expected,
    eval_case.metadata,
    eval_case.review_status,
    eval_case.reviewed_by::text AS reviewed_by,
    eval_case.reviewed_at::text AS reviewed_at,
    eval_case.review_note,
    eval_case.created_at::text AS created_at
FROM ai_eval_case eval_case
JOIN ai_eval_dataset dataset
    ON dataset.id = eval_case.eval_dataset_id
WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
  AND dataset.id = CAST(:dataset_id AS uuid)
ORDER BY eval_case.created_at DESC
LIMIT 200
"""

EVAL_CASE_BY_ID_SQL = """
SELECT
    eval_case.id::text AS id,
    eval_case.eval_dataset_id::text AS eval_dataset_id,
    eval_case.case_type,
    eval_case.input,
    eval_case.expected,
    eval_case.metadata,
    eval_case.review_status,
    eval_case.reviewed_by::text AS reviewed_by,
    eval_case.reviewed_at::text AS reviewed_at,
    eval_case.review_note,
    eval_case.created_at::text AS created_at
FROM ai_eval_case eval_case
JOIN ai_eval_dataset dataset
    ON dataset.id = eval_case.eval_dataset_id
WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
  AND eval_case.id = CAST(:case_id AS uuid)
"""

EVAL_CASES_FOR_RUN_SQL = """
SELECT
    eval_case.id::text AS id,
    eval_case.eval_dataset_id::text AS eval_dataset_id,
    eval_case.case_type,
    eval_case.input,
    eval_case.expected,
    eval_case.metadata,
    eval_case.review_status,
    eval_case.reviewed_by::text AS reviewed_by,
    eval_case.reviewed_at::text AS reviewed_at,
    eval_case.review_note,
    eval_case.created_at::text AS created_at
FROM ai_eval_case eval_case
JOIN ai_eval_dataset dataset
    ON dataset.id = eval_case.eval_dataset_id
WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
  AND eval_case.eval_dataset_id = CAST(:dataset_id AS uuid)
  AND eval_case.id::text = ANY(CAST(:case_ids AS text[]))
ORDER BY eval_case.created_at DESC
"""

EVAL_RUN_SQL = """
SELECT
    run.id::text AS id,
    run.tenant_id::text AS tenant_id,
    run.eval_dataset_id::text AS eval_dataset_id,
    dataset.code AS dataset_code,
    run.status,
    run.summary,
    run.created_by::text AS created_by,
    count(result.id)::bigint AS result_count,
    count(result.id) FILTER (WHERE result.status = 'passed')::bigint AS passed_count,
    count(result.id) FILTER (WHERE result.status <> 'passed')::bigint AS failed_count,
    run.created_at::text AS created_at,
    run.finished_at::text AS finished_at
FROM ai_eval_run run
JOIN ai_eval_dataset dataset
    ON dataset.id = run.eval_dataset_id
LEFT JOIN ai_eval_result result
    ON result.eval_run_id = run.id
WHERE run.tenant_id = CAST(:tenant_id AS uuid)
GROUP BY run.id, dataset.code
"""

EVAL_RUN_BY_ID_SQL = """
SELECT
    run.id::text AS id,
    run.tenant_id::text AS tenant_id,
    run.eval_dataset_id::text AS eval_dataset_id,
    dataset.code AS dataset_code,
    run.status,
    run.summary,
    run.created_by::text AS created_by,
    count(result.id)::bigint AS result_count,
    count(result.id) FILTER (WHERE result.status = 'passed')::bigint AS passed_count,
    count(result.id) FILTER (WHERE result.status <> 'passed')::bigint AS failed_count,
    run.created_at::text AS created_at,
    run.finished_at::text AS finished_at
FROM ai_eval_run run
JOIN ai_eval_dataset dataset
    ON dataset.id = run.eval_dataset_id
LEFT JOIN ai_eval_result result
    ON result.eval_run_id = run.id
WHERE run.tenant_id = CAST(:tenant_id AS uuid)
  AND run.id = CAST(:run_id AS uuid)
GROUP BY run.id, dataset.code
"""

EVAL_RESULT_SQL = """
SELECT
    result.id::text AS id,
    result.eval_run_id::text AS eval_run_id,
    result.eval_case_id::text AS eval_case_id,
    eval_case.case_type,
    result.status,
    result.metrics,
    result.output,
    result.error_message,
    result.created_at::text AS created_at
FROM ai_eval_result result
JOIN ai_eval_case eval_case
    ON eval_case.id = result.eval_case_id
JOIN ai_eval_run run
    ON run.id = result.eval_run_id
WHERE run.tenant_id = CAST(:tenant_id AS uuid)
  AND result.eval_run_id = CAST(:run_id AS uuid)
ORDER BY result.created_at ASC
"""

EVAL_TREND_SQL = """
SELECT
    date_trunc('day', run.created_at)::date::text AS bucket_date,
    count(DISTINCT run.id)::bigint AS run_count,
    avg((run.summary->>'average_score')::float8) AS average_score,
    count(result.id) FILTER (WHERE result.status = 'passed')::bigint AS passed_count,
    count(result.id) FILTER (WHERE result.status <> 'passed')::bigint AS failed_count
FROM ai_eval_run run
LEFT JOIN ai_eval_result result
    ON result.eval_run_id = run.id
WHERE run.tenant_id = CAST(:tenant_id AS uuid)
  AND (CAST(:dataset_id AS uuid) IS NULL OR run.eval_dataset_id = CAST(:dataset_id AS uuid))
GROUP BY 1
ORDER BY 1 ASC
LIMIT 90
"""


def _dataset_from_row(row: Mapping[str, Any]) -> EvalDatasetSummary:
    dataset: EvalDatasetSummary = EvalDatasetSummary.model_validate(
        {
            "id": row["id"],
            "code": row["code"],
            "name": row["name"],
            "description": row["description"],
            "case_count": row["case_count"],
            "run_count": row["run_count"],
            "latest_run_status": row["latest_run_status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    )
    return dataset


def _case_from_row(row: Mapping[str, Any]) -> EvalCaseSummary:
    case: EvalCaseSummary = EvalCaseSummary.model_validate(
        {
            "id": row["id"],
            "eval_dataset_id": row["eval_dataset_id"],
            "case_type": row["case_type"],
            "input": json_object(row["input"]),
            "expected": json_object(row["expected"]),
            "metadata": json_object(row["metadata"]),
            "review_status": row["review_status"],
            "reviewed_by": row["reviewed_by"],
            "reviewed_at": row["reviewed_at"],
            "review_note": row["review_note"],
            "created_at": row["created_at"],
        }
    )
    return case


def _run_from_row(row: Mapping[str, Any]) -> EvalRunSummary:
    run: EvalRunSummary = EvalRunSummary.model_validate(
        {
            "id": row["id"],
            "eval_dataset_id": row["eval_dataset_id"],
            "dataset_code": row["dataset_code"],
            "status": row["status"],
            "summary": json_object(row["summary"]),
            "created_by": row["created_by"],
            "result_count": row["result_count"],
            "passed_count": row["passed_count"],
            "failed_count": row["failed_count"],
            "created_at": row["created_at"],
            "finished_at": row["finished_at"],
        }
    )
    return run


def _result_from_row(row: Mapping[str, Any]) -> EvalResultSummary:
    result: EvalResultSummary = EvalResultSummary.model_validate(
        {
            "id": row["id"],
            "eval_run_id": row["eval_run_id"],
            "eval_case_id": row["eval_case_id"],
            "case_type": row["case_type"],
            "status": row["status"],
            "metrics": json_object(row["metrics"]),
            "output": json_object(row["output"]),
            "error_message": row["error_message"],
            "created_at": row["created_at"],
        }
    )
    return result
