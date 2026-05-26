from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.application.audit import AuditApplicationService
from pivot.application.training import TrainingApplicationService
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.domain.training import (
    CreateAppRequest,
    CreateTrainingTaskRequest,
    GenerateTrainingQuizRequest,
    PublishAppRequest,
    RagAskRequest,
    SubmitQuizRequest,
    TrainingFeedbackRequest,
    TrainingRagFeedbackRequest,
    UpdateAppRequest,
)
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.training import TrainingRepository

router = APIRouter()

TRAINING_VIEW_PERMISSIONS = (
    "training:tasks:view",
    "training:tasks:manage",
    "ai:apps:manage",
)

TRAINING_MANAGE_PERMISSIONS = ("training:tasks:manage", "ai:apps:manage")


@router.get("/api/admin/apps")
async def admin_apps(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:apps:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    apps = await _service(session, context).list_apps()
    return api_envelope([app.model_dump() for app in apps])


@router.post("/api/admin/apps")
async def admin_create_app(
    request: Request,
    create_request: CreateAppRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:apps:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    app = await _service(session, context).create_app(
        user_id=context.user_id,
        request=create_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.app.create",
        resource_type="ai_app",
        resource_id=app.id,
    )
    return api_envelope(app.model_dump())


@router.patch("/api/admin/apps/{app_id}")
async def admin_update_app(
    request: Request,
    app_id: str,
    update_request: UpdateAppRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:apps:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    app = await _service(session, context).update_app(
        user_id=context.user_id,
        app_id=app_id,
        request=update_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.app.update",
        resource_type="ai_app",
        resource_id=app.id,
    )
    return api_envelope(app.model_dump())


@router.post("/api/admin/apps/{app_id}/publish")
async def admin_publish_app(
    request: Request,
    app_id: str,
    publish_request: PublishAppRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:apps:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    release = await _service(session, context).publish_app(
        user_id=context.user_id,
        app_id=app_id,
        request=publish_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.app.publish",
        resource_type="ai_app",
        resource_id=release.app_id,
    )
    return api_envelope(release.model_dump())


@router.get("/api/admin/training/tasks")
async def admin_training_tasks(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission(*TRAINING_MANAGE_PERMISSIONS)),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    tasks = await _service(session, context).list_admin_tasks(context.user_id)
    return api_envelope([task.model_dump() for task in tasks])


@router.get("/api/admin/training/tasks/{task_id}")
async def admin_training_task(
    task_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission(*TRAINING_MANAGE_PERMISSIONS)),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    detail = await _service(session, context).admin_task_detail(context.user_id, task_id)
    return api_envelope(detail.model_dump())


@router.post("/api/admin/training/tasks")
async def admin_create_training_task(
    request: Request,
    create_request: CreateTrainingTaskRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission(*TRAINING_MANAGE_PERMISSIONS)),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    detail = await _service(session, context).create_task(
        user_id=context.user_id,
        request=create_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="training.task.create",
        resource_type="training_task",
        resource_id=detail.task.id,
    )
    return api_envelope(detail.model_dump())


@router.post("/api/admin/training/tasks/{task_id}/publish")
async def admin_publish_training_task(
    request: Request,
    task_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission(*TRAINING_MANAGE_PERMISSIONS)),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    detail = await _service(session, context).publish_task(
        user_id=context.user_id,
        task_id=task_id,
    )
    await _record_audit(
        request,
        session,
        context,
        action="training.task.publish",
        resource_type="training_task",
        resource_id=detail.task.id,
    )
    return api_envelope(detail.model_dump())


@router.post("/api/admin/training/tasks/{task_id}/quiz/generate")
async def admin_generate_training_quiz(
    request: Request,
    task_id: str,
    generate_request: GenerateTrainingQuizRequest,
    context: Annotated[
        TenantContext,
        Depends(
            require_any_permission(
                "ai:skills:manage",
                "training:tasks:manage",
                "ai:apps:manage",
            )
        ),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    response = await _service(session, context).generate_quiz(
        user_id=context.user_id,
        task_id=task_id,
        request=generate_request,
        enforce_visible=False,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.skill.training_quiz.generate",
        resource_type="training_quiz",
        resource_id=response.quiz_id,
        trace_id=response.rag.get("trace_id") if isinstance(response.rag, dict) else None,
    )
    return api_envelope(response.model_dump())


@router.get("/api/admin/training/records")
async def admin_training_records(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("training:records:view", "ai:apps:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    records = await _service(session, context).tenant_records()
    return api_envelope([record.model_dump() for record in records])


@router.get("/api/training/app")
async def training_workspace(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission(*TRAINING_VIEW_PERMISSIONS)),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    workspace = await _service(session, context).workspace(context.user_id)
    return api_envelope(workspace.model_dump())


@router.get("/api/training/tasks")
async def training_tasks(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission(*TRAINING_VIEW_PERMISSIONS)),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    tasks = await _service(session, context).list_tasks(context.user_id)
    return api_envelope([task.model_dump() for task in tasks])


@router.get("/api/training/tasks/{task_id}")
async def training_task(
    task_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission(*TRAINING_VIEW_PERMISSIONS)),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    detail = await _service(session, context).task_detail(context.user_id, task_id)
    return api_envelope(detail.model_dump())


@router.post("/api/training/tasks/{task_id}/start")
async def training_start_task(
    task_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission(*TRAINING_VIEW_PERMISSIONS)),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    progress = await _service(session, context).start_task(context.user_id, task_id)
    return api_envelope(progress.model_dump())


@router.post("/api/training/tasks/{task_id}/ask")
async def training_ask(
    request: Request,
    task_id: str,
    ask_request: RagAskRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("training:ask", "ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    response = await _service(session, context).ask(
        user_id=context.user_id,
        task_id=task_id,
        request=ask_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="training.ask",
        resource_type="training_task",
        resource_id=task_id,
        trace_id=response.rag.trace_id,
    )
    return api_envelope(response.model_dump())


@router.post("/api/training/tasks/{task_id}/citations/click")
async def training_citation_click(
    task_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("training:ask", "ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    progress = await _service(session, context).citation_click(context.user_id, task_id)
    return api_envelope(progress.model_dump())


@router.get("/api/training/tasks/{task_id}/quiz")
async def training_quiz(
    task_id: str,
    context: Annotated[
        TenantContext,
        Depends(
            require_any_permission(
                "training:quiz:answer",
                "training:tasks:view",
                "training:tasks:manage",
            )
        ),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    quiz = await _service(session, context).quiz_detail(context.user_id, task_id)
    return api_envelope(quiz.model_dump())


@router.post("/api/training/tasks/{task_id}/quiz/generate")
async def training_generate_quiz(
    request: Request,
    task_id: str,
    generate_request: GenerateTrainingQuizRequest,
    context: Annotated[
        TenantContext,
        Depends(
            require_any_permission(
                "training:quiz:answer",
                "training:tasks:manage",
                "ai:skills:manage",
            )
        ),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    response = await _service(session, context).generate_quiz(
        user_id=context.user_id,
        task_id=task_id,
        request=generate_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="training.quiz.generate",
        resource_type="training_quiz",
        resource_id=response.quiz_id,
        trace_id=response.rag.get("trace_id") if isinstance(response.rag, dict) else None,
    )
    return api_envelope(response.model_dump())


@router.post("/api/training/tasks/{task_id}/quiz/attempts")
async def training_create_quiz_attempt(
    task_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("training:quiz:answer")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    attempt = await _service(session, context).create_quiz_attempt(
        user_id=context.user_id,
        task_id=task_id,
    )
    return api_envelope(attempt.model_dump())


@router.post("/api/training/quiz-attempts/{attempt_id}/submit")
async def training_submit_quiz_attempt(
    request: Request,
    attempt_id: str,
    submit_request: SubmitQuizRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("training:quiz:answer")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    result = await _service(session, context).submit_quiz_attempt(
        user_id=context.user_id,
        attempt_id=attempt_id,
        request=submit_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="training.quiz.submit",
        resource_type="training_quiz_attempt",
        resource_id=result.attempt.id,
    )
    return api_envelope(result.model_dump())


@router.get("/api/training/records")
async def training_records(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("training:records:self", "training:records:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    records = await _service(session, context).records(context.user_id)
    return api_envelope([record.model_dump() for record in records])


@router.get("/api/training/notifications")
async def training_notifications(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission(*TRAINING_VIEW_PERMISSIONS)),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    notifications = await _service(session, context).notifications(context.user_id)
    return api_envelope([notification.model_dump() for notification in notifications])


@router.post("/api/training/tasks/{task_id}/feedback")
async def training_feedback(
    task_id: str,
    feedback_request: TrainingFeedbackRequest,
    context: Annotated[
        TenantContext,
        Depends(
            require_any_permission(
                "training:ask",
                "training:quiz:answer",
                "training:records:self",
            )
        ),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    feedback = await _service(session, context).record_feedback(
        user_id=context.user_id,
        task_id=task_id,
        request=feedback_request,
    )
    return api_envelope(feedback.model_dump())


@router.post("/api/training/tasks/{task_id}/rag-runs/{rag_run_id}/feedback")
async def training_rag_feedback(
    task_id: str,
    rag_run_id: str,
    feedback_request: TrainingRagFeedbackRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("training:ask", "ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    feedback = await _service(session, context).record_rag_feedback(
        user_id=context.user_id,
        task_id=task_id,
        rag_run_id=rag_run_id,
        request=feedback_request,
    )
    return api_envelope(feedback.model_dump())


def _service(
    session: AsyncSession,
    context: TenantContext,
) -> TrainingApplicationService:
    return TrainingApplicationService(TrainingRepository(session, context.tenant_id))


async def _record_audit(
    request: Request,
    session: AsyncSession,
    context: TenantContext,
    *,
    action: str,
    resource_type: str,
    resource_id: str,
    trace_id: str | None = None,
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
            trace_id=trace_id,
        )
    )
