from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.application.audit import AuditApplicationService
from pivot.application.eval import EvalApplicationService
from pivot.application.scheduler import SchedulerApplicationService
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.domain.eval import (
    CreateEvalCaseFromFeedbackRequest,
    CreateEvalCaseRequest,
    CreateEvalDatasetRequest,
    CreateEvalRunRequest,
    ReviewEvalCaseRequest,
    UpdateEvalCaseRequest,
    UpdateEvalDatasetRequest,
)
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.eval import EvalRepository
from pivot.infrastructure.repositories.scheduler import SchedulerRepository

router = APIRouter()


@router.get("/api/admin/evals/datasets")
async def admin_eval_datasets(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    datasets = await _service(session, context).list_datasets()
    return api_envelope([dataset.model_dump() for dataset in datasets])


@router.post("/api/admin/evals/datasets")
async def admin_create_eval_dataset(
    request: Request,
    create_request: CreateEvalDatasetRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    dataset = await _service(session, context).create_dataset(create_request)
    await _record_audit(
        request,
        session,
        context,
        action="ai.eval.dataset.create",
        resource_type="ai_eval_dataset",
        resource_id=dataset.id,
    )
    return api_envelope(dataset.model_dump())


@router.patch("/api/admin/evals/datasets/{eval_dataset_id}")
async def admin_update_eval_dataset(
    eval_dataset_id: str,
    update_request: UpdateEvalDatasetRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    dataset = await _service(session, context).update_dataset(
        eval_dataset_id,
        update_request,
    )
    return api_envelope(dataset.model_dump())


@router.delete("/api/admin/evals/datasets/{eval_dataset_id}")
async def admin_delete_eval_dataset(
    eval_dataset_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    deleted = await _service(session, context).delete_dataset(eval_dataset_id)
    return api_envelope(deleted.model_dump())


@router.get("/api/admin/evals/datasets/{eval_dataset_id}/cases")
async def admin_eval_cases(
    eval_dataset_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    cases = await _service(session, context).list_cases(eval_dataset_id)
    return api_envelope([case.model_dump() for case in cases])


@router.post("/api/admin/evals/datasets/{eval_dataset_id}/cases")
async def admin_create_eval_case(
    eval_dataset_id: str,
    create_request: CreateEvalCaseRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    case = await _service(session, context).create_case(
        eval_dataset_id,
        create_request,
    )
    return api_envelope(case.model_dump())


@router.post("/api/admin/evals/datasets/{eval_dataset_id}/cases/from-feedback")
async def admin_create_eval_case_from_feedback(
    eval_dataset_id: str,
    create_request: CreateEvalCaseFromFeedbackRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    case = await _service(session, context).create_case_from_feedback(
        eval_dataset_id,
        create_request,
    )
    return api_envelope(case.model_dump())


@router.patch("/api/admin/evals/cases/{eval_case_id}")
async def admin_update_eval_case(
    eval_case_id: str,
    update_request: UpdateEvalCaseRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    case = await _service(session, context).update_case(eval_case_id, update_request)
    return api_envelope(case.model_dump())


@router.delete("/api/admin/evals/cases/{eval_case_id}")
async def admin_delete_eval_case(
    eval_case_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    deleted = await _service(session, context).delete_case(eval_case_id)
    return api_envelope(deleted.model_dump())


@router.post("/api/admin/evals/cases/{eval_case_id}/review")
async def admin_review_eval_case(
    request: Request,
    eval_case_id: str,
    review_request: ReviewEvalCaseRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    case = await _service(session, context).review_case(
        user_id=context.user_id,
        case_id=eval_case_id,
        request=review_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.eval.case.review",
        resource_type="ai_eval_case",
        resource_id=case.id,
    )
    return api_envelope(case.model_dump())


@router.get("/api/admin/evals/trends")
async def admin_eval_trends(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
    dataset_id: str | None = None,
) -> dict[str, object]:
    trends = await _service(session, context).metric_trends(dataset_id)
    return api_envelope([trend.model_dump() for trend in trends])


@router.get("/api/admin/evals/runs")
async def admin_eval_runs(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    runs = await _service(session, context).list_runs()
    return api_envelope([run.model_dump() for run in runs])


@router.post("/api/admin/evals/runs")
async def admin_create_eval_run(
    request: Request,
    create_request: CreateEvalRunRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = _service(session, context)
    if _should_queue_eval_run(create_request):
        detail, _job = await service.enqueue_run(
            user_id=context.user_id,
            request=create_request,
        )
        action = "ai.eval.run.enqueue"
    else:
        detail = await service.create_run(
            user_id=context.user_id,
            request=create_request,
        )
        action = "ai.eval.run.create"
    await _record_audit(
        request,
        session,
        context,
        action=action,
        resource_type="ai_eval_run",
        resource_id=detail.run.id,
    )
    return api_envelope(detail.model_dump())


@router.get("/api/admin/evals/runs/{eval_run_id}")
async def admin_eval_run(
    eval_run_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    detail = await _service(session, context).run_detail(eval_run_id)
    return api_envelope(detail.model_dump())


@router.get("/api/admin/evals/runs/{eval_run_id}/export")
async def admin_export_eval_run(
    eval_run_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
    format: str | None = None,
) -> dict[str, object]:
    report = await _service(session, context).export_report(eval_run_id, format)
    return api_envelope(report.model_dump())


@router.get("/api/admin/evals/runs/{eval_run_id}/results")
async def admin_eval_results(
    eval_run_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:evals:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    results = await _service(session, context).results_for_run(eval_run_id)
    return api_envelope([result.model_dump() for result in results])


def _service(
    session: AsyncSession,
    context: TenantContext,
) -> EvalApplicationService:
    return EvalApplicationService(
        EvalRepository(session, context.tenant_id),
        SchedulerApplicationService(SchedulerRepository(session, context.tenant_id)),
    )


def _should_queue_eval_run(request: CreateEvalRunRequest) -> bool:
    config = request.config or {}
    return (
        config.get("execution_mode") == "queued"
        or config.get("async") is True
        or config.get("run_async") is True
    )


async def _record_audit(
    request: Request,
    session: AsyncSession,
    context: TenantContext,
    *,
    action: str,
    resource_type: str,
    resource_id: str,
) -> None:
    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=AuditOutcome.SUCCESS,
            request_id=getattr(request.state, "request_id", None),
        )
    )
