from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import get_tenant_context, request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.application.audit import AuditApplicationService
from pivot.application.scheduler import SchedulerApplicationService
from pivot.domain.audit import AuditEvent
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.scheduler import SchedulerRepository

router = APIRouter()


@router.post("/api/admin/audit/mock")
async def admin_audit_mock(
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    event = AuditEvent.skeleton("ai.audit.mock")
    await AuditApplicationService(AuditRepository(session)).record(event)
    return api_envelope(event.model_dump())


@router.post(
    "/api/admin/jobs/mock",
    dependencies=[Depends(require_any_permission("ai:dashboard:view"))],
)
async def admin_jobs_mock(
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    result = await SchedulerApplicationService(
        SchedulerRepository(session, context.tenant_id)
    ).run_mock_job_flow()
    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="sys.job.mock",
            resource_type="sys_job",
            resource_id=result.enqueued.id,
            outcome="success",
            trace_id=None,
        )
    )
    return api_envelope(result.model_dump())
