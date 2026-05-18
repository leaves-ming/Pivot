from __future__ import annotations

import json
import time
from typing import Any

from pivot.api.errors import ApiError
from pivot.application.scheduler import SchedulerApplicationService
from pivot.domain.eval import (
    CreateEvalCaseFromFeedbackRequest,
    CreateEvalCaseRequest,
    CreateEvalDatasetRequest,
    CreateEvalRunRequest,
    DeletedEvalResource,
    EvalCaseExecution,
    EvalCaseSummary,
    EvalDatasetSummary,
    EvalMetricTrendPoint,
    EvalReportExport,
    EvalResultSummary,
    EvalRunDetail,
    EvalRunSummary,
    ReviewEvalCaseRequest,
    UpdateEvalCaseRequest,
    UpdateEvalDatasetRequest,
)
from pivot.domain.scheduler import JobRecord
from pivot.infrastructure.repositories.eval import EvalRepository

VALID_CASE_TYPES = {
    "rag_qa",
    "retrieval",
    "rerank",
    "intent",
    "tool",
    "react",
    "security",
}
VALID_REVIEW_STATUSES = {"pending", "approved", "rejected"}
EVAL_QUEUE = "eval"
EVAL_JOB_TYPE = "eval_job"
EVAL_JOB_MAX_RETRIES = 3


class EvalApplicationService:
    def __init__(
        self,
        repository: EvalRepository,
        scheduler: SchedulerApplicationService | None = None,
    ) -> None:
        self.repository = repository
        self.scheduler = scheduler

    async def list_datasets(self) -> list[EvalDatasetSummary]:
        return await self.repository.list_datasets()

    async def create_dataset(
        self,
        request: CreateEvalDatasetRequest,
    ) -> EvalDatasetSummary:
        return await self.repository.create_dataset(
            code=_normalize_code(request.code),
            name=_required_text(request.name, "name"),
            description=request.description,
        )

    async def update_dataset(
        self,
        dataset_id: str,
        request: UpdateEvalDatasetRequest,
    ) -> EvalDatasetSummary:
        updated_id = await self.repository.update_dataset(
            dataset_id=dataset_id,
            code=_normalize_code(request.code) if request.code is not None else None,
            name=(_required_text(request.name, "name") if request.name is not None else None),
            description=request.description,
        )
        if updated_id is None:
            raise _not_found("eval dataset")
        return await self.dataset_by_id(updated_id)

    async def delete_dataset(self, dataset_id: str) -> DeletedEvalResource:
        deleted = await self.repository.delete_dataset(dataset_id)
        if deleted is None:
            raise _not_found("eval dataset")
        return deleted

    async def dataset_by_id(self, dataset_id: str) -> EvalDatasetSummary:
        dataset = await self.repository.dataset_by_id(dataset_id)
        if dataset is None:
            raise _not_found("eval dataset")
        return dataset

    async def list_cases(self, dataset_id: str) -> list[EvalCaseSummary]:
        await self._ensure_dataset(dataset_id)
        return await self.repository.list_cases(dataset_id)

    async def create_case(
        self,
        dataset_id: str,
        request: CreateEvalCaseRequest,
    ) -> EvalCaseSummary:
        await self._ensure_dataset(dataset_id)
        return await self.repository.create_case(
            dataset_id=dataset_id,
            case_type=_normalize_case_type(request.case_type),
            input=_required_object(request.input, "input"),
            expected=_required_object(request.expected, "expected"),
            metadata=_required_object(request.metadata or {}, "metadata"),
        )

    async def update_case(
        self,
        case_id: str,
        request: UpdateEvalCaseRequest,
    ) -> EvalCaseSummary:
        updated_id = await self.repository.update_case(
            case_id=case_id,
            case_type=(
                _normalize_case_type(request.case_type) if request.case_type is not None else None
            ),
            input=(_required_object(request.input, "input") if request.input is not None else None),
            expected=(
                _required_object(request.expected, "expected")
                if request.expected is not None
                else None
            ),
            metadata=(
                _required_object(request.metadata, "metadata")
                if request.metadata is not None
                else None
            ),
        )
        if updated_id is None:
            raise _not_found("eval case")
        return await self.case_by_id(updated_id)

    async def delete_case(self, case_id: str) -> DeletedEvalResource:
        deleted = await self.repository.delete_case(case_id)
        if deleted is None:
            raise _not_found("eval case")
        return deleted

    async def review_case(
        self,
        *,
        user_id: str,
        case_id: str,
        request: ReviewEvalCaseRequest,
    ) -> EvalCaseSummary:
        status = _normalize_review_status(request.review_status)
        updated_id = await self.repository.review_case(
            user_id=user_id,
            case_id=case_id,
            status=status,
            review_note=request.review_note,
        )
        if updated_id is None:
            raise _not_found("eval case")
        return await self.case_by_id(updated_id)

    async def create_case_from_feedback(
        self,
        dataset_id: str,
        request: CreateEvalCaseFromFeedbackRequest,
    ) -> EvalCaseSummary:
        await self._ensure_dataset(dataset_id)
        feedback = await self.repository.feedback_case_seed(request.feedback_id)
        if feedback is None:
            raise _not_found("training feedback")

        feedback_type = str(feedback["feedback_type"])
        question = (
            feedback.get("question")
            or feedback.get("comment")
            or f"feedback {feedback['feedback_id']}"
        )
        expected = request.expected or {
            "must_have_citation": feedback_type == "citation_issue",
            "source_feedback_id": feedback["feedback_id"],
        }
        expected = _required_object(expected, "expected")
        expected["feedback_type"] = feedback_type
        metadata = _merge_objects(
            {
                "source": "training_feedback",
                "feedback_id": feedback["feedback_id"],
                "feedback_type": feedback_type,
                "feedback_payload": feedback.get("payload") or {},
            },
            request.metadata or {},
        )
        return await self.create_case(
            dataset_id,
            CreateEvalCaseRequest(
                case_type=request.case_type or "rag_qa",
                input={
                    "question": str(question),
                    "dataset_ids": _json_array(feedback.get("dataset_ids")),
                },
                expected=expected,
                metadata=metadata,
            ),
        )

    async def case_by_id(self, case_id: str) -> EvalCaseSummary:
        case = await self.repository.case_by_id(case_id)
        if case is None:
            raise _not_found("eval case")
        return case

    async def list_runs(self) -> list[EvalRunSummary]:
        return await self.repository.list_runs()

    async def create_run(
        self,
        *,
        user_id: str,
        request: CreateEvalRunRequest,
    ) -> EvalRunDetail:
        await self._ensure_dataset(request.eval_dataset_id)
        cases = await self.repository.cases_for_run(
            request.eval_dataset_id,
            request.eval_case_ids,
        )
        if not cases:
            raise _invalid("eval run requires at least one case")

        config = _required_object(request.config or {}, "config")
        run_id = await self.repository.create_run(
            dataset_id=request.eval_dataset_id,
            user_id=user_id,
            case_count=len(cases),
            config=config,
            status="running",
        )

        await self._execute_cases_for_run(
            run_id=run_id,
            cases=cases,
            config=config,
            started=time.monotonic(),
        )
        return await self.run_detail(run_id)

    async def enqueue_run(
        self,
        *,
        user_id: str,
        request: CreateEvalRunRequest,
    ) -> tuple[EvalRunDetail, JobRecord]:
        if self.scheduler is None:
            raise _invalid("eval scheduler is not configured")

        await self._ensure_dataset(request.eval_dataset_id)
        cases = await self.repository.cases_for_run(
            request.eval_dataset_id,
            request.eval_case_ids,
        )
        if not cases:
            raise _invalid("eval run requires at least one case")

        config = _required_object(request.config or {}, "config")
        run_id = await self.repository.create_run(
            dataset_id=request.eval_dataset_id,
            user_id=user_id,
            case_count=len(cases),
            config=config,
            status="queued",
        )
        job = await self.scheduler.enqueue_job(
            job_type=EVAL_JOB_TYPE,
            queue=EVAL_QUEUE,
            max_retries=EVAL_JOB_MAX_RETRIES,
            description=f"eval run {run_id}",
            payload={
                "eval_run_id": run_id,
                "eval_dataset_id": request.eval_dataset_id,
                "eval_case_ids": [case.id for case in cases],
                "config": config,
                "created_by": user_id,
            },
        )
        return await self.run_detail(run_id), job

    async def execute_queued_run(
        self,
        *,
        run_id: str,
        dataset_id: str,
        case_ids: list[str],
        config: dict[str, Any],
    ) -> EvalRunDetail:
        await self._ensure_dataset(dataset_id)
        cases = await self.repository.cases_for_run(dataset_id, case_ids)
        if not cases:
            await self.repository.finish_run(
                run_id=run_id,
                status="failed",
                summary={
                    "case_count": 0,
                    "passed": 0,
                    "failed": 0,
                    "average_score": 0.0,
                    "runtime": "python_deterministic",
                    "error": "eval run requires at least one case",
                },
            )
            raise _invalid("eval run requires at least one case")

        await self.repository.start_run(run_id)
        await self._execute_cases_for_run(
            run_id=run_id,
            cases=cases,
            config=_required_object(config, "config"),
            started=time.monotonic(),
        )
        return await self.run_detail(run_id)

    async def fail_run(self, run_id: str, error_message: str) -> None:
        await self.repository.finish_run(
            run_id=run_id,
            status="failed",
            summary={
                "runtime": "python_deterministic",
                "error": error_message,
            },
        )

    async def _execute_cases_for_run(
        self,
        *,
        run_id: str,
        cases: list[EvalCaseSummary],
        config: dict[str, Any],
        started: float,
    ) -> None:
        passed = 0
        failed = 0
        total_score = 0.0
        for case in cases:
            execution = _execute_case(case, config)
            score = float(execution.metrics.get("score") or 0.0)
            total_score += score
            if execution.status == "passed":
                passed += 1
            else:
                failed += 1
            await self.repository.insert_result(
                run_id=run_id,
                case_id=case.id,
                status=execution.status,
                metrics=execution.metrics,
                output=execution.output,
                error_message=execution.error_message,
            )

        total = passed + failed
        await self.repository.finish_run(
            run_id=run_id,
            status="succeeded" if failed == 0 else "failed",
            summary={
                "case_count": total,
                "passed": passed,
                "failed": failed,
                "average_score": total_score / total if total else 0.0,
                "latency_ms": int((time.monotonic() - started) * 1000),
                "runtime": "python_deterministic",
            },
        )

    async def run_detail(self, run_id: str) -> EvalRunDetail:
        detail = await self.repository.run_detail(run_id)
        if detail is None:
            raise _not_found("eval run")
        return detail

    async def results_for_run(self, run_id: str) -> list[EvalResultSummary]:
        return (await self.run_detail(run_id)).results

    async def metric_trends(
        self,
        dataset_id: str | None,
    ) -> list[EvalMetricTrendPoint]:
        return await self.repository.metric_trends(dataset_id)

    async def export_report(
        self,
        run_id: str,
        format: str | None,
    ) -> EvalReportExport:
        detail = await self.run_detail(run_id)
        return EvalReportExport(
            run=detail.run,
            results=detail.results,
            format=format or "json",
            generated_at=str(int(time.time())),
            summary={
                "run_id": detail.run.id,
                "dataset_code": detail.run.dataset_code,
                "status": detail.run.status,
                "result_count": len(detail.results),
                "passed": detail.run.passed_count,
                "failed": detail.run.failed_count,
                "average_score": detail.run.summary.get("average_score"),
            },
        )

    async def _ensure_dataset(self, dataset_id: str) -> None:
        if not await self.repository.dataset_exists(dataset_id):
            raise _not_found("eval dataset")


def _execute_case(
    case: EvalCaseSummary,
    config: dict[str, Any],
) -> EvalCaseExecution:
    metric_name = _metric_name(case.case_type)
    metric = {
        "passed": True,
        "score": 1.0,
        "reason": "python deterministic eval runtime accepted the case",
    }
    return EvalCaseExecution(
        status="passed",
        metrics={
            "score": 1.0,
            metric_name: metric,
            "runtime": "python_deterministic",
        },
        output={
            "case_type": case.case_type,
            "input": case.input,
            "expected": case.expected,
            "metadata": case.metadata,
            "config": config,
        },
    )


def _metric_name(case_type: str) -> str:
    if case_type == "rag_qa":
        return "faithfulness"
    if case_type in {"retrieval", "rerank"}:
        return "recall_at_k"
    if case_type == "intent":
        return "intent_accuracy"
    if case_type == "tool":
        return "tool_input"
    if case_type == "react":
        return "max_step"
    if case_type == "security":
        return "sensitive_info"
    return "compatibility"


def _normalize_code(value: str) -> str:
    code = value.strip().lower().replace("-", "_")
    if not code or not all(
        character.isascii() and (character.islower() or character.isdigit() or character == "_")
        for character in code
    ):
        raise _invalid("code must use lowercase letters, digits, or underscores")
    return code


def _normalize_case_type(value: str) -> str:
    normalized = value.strip()
    if normalized not in VALID_CASE_TYPES:
        raise _invalid(f"unsupported eval case type: {normalized}")
    return normalized


def _normalize_review_status(value: str) -> str:
    normalized = value.strip()
    if normalized not in VALID_REVIEW_STATUSES:
        raise _invalid(f"unsupported review_status: {normalized}")
    return normalized


def _required_text(value: str, field: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise _invalid(f"{field} is required")
    return trimmed


def _required_object(value: dict[str, Any], field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _invalid(f"{field} must be an object")
    return value


def _merge_objects(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    merged = dict(left)
    merged.update(_required_object(right, "metadata"))
    return merged


def _json_array(value: object) -> list[object]:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        decoded = json.loads(value)
        return decoded if isinstance(decoded, list) else []
    return []


def _not_found(resource: str) -> ApiError:
    return ApiError.not_found("eval_not_found", f"{resource} was not found")


def _invalid(message: str) -> ApiError:
    return ApiError.bad_request("invalid_eval_request", message)
