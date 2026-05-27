from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.application.agent import AgentApplicationService
from pivot.application.audit import AuditApplicationService
from pivot.domain.agent import (
    CancelProviderCallLeaseResponse,
    CreateAgentRunRequest,
    ResumeAgentRunRequest,
)
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.infrastructure.repositories.agent import AgentRepository
from pivot.infrastructure.repositories.audit import AuditRepository

router = APIRouter()


@router.get("/api/admin/agents")
async def admin_agents(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage", "ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    agents = await service.list_agents()
    return api_envelope([agent.model_dump() for agent in agents])


@router.get("/api/admin/agents/runs")
async def admin_agent_runs(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage", "ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    runs = await service.list_runs()
    return api_envelope([run.model_dump() for run in runs])


@router.get("/api/admin/agents/approvals")
async def admin_agent_approvals(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage", "ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    approvals = await service.list_approval_queue()
    return api_envelope([approval.model_dump() for approval in approvals])


@router.get("/api/admin/agents/runs/{agent_run_id}")
async def admin_agent_run(
    agent_run_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage", "ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    detail = await service.get_run_detail(agent_run_id)
    return api_envelope(detail.model_dump())


@router.post("/api/admin/agents/runs")
async def admin_create_agent_run(
    request: Request,
    create_request: CreateAgentRunRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    response = await service.create_run(user_id=context.user_id, request=create_request)
    await _record_audit(
        request,
        session,
        context,
        action="ai.agent.run.create",
        resource_type="ai_agent_run",
        resource_id=response.detail.run.id,
        trace_id=response.detail.run.run_id,
    )
    return api_envelope(response.model_dump())


@router.post("/api/admin/agents/runs/{agent_run_id}/resume")
async def admin_resume_agent_run(
    request: Request,
    agent_run_id: str,
    resume_request: ResumeAgentRunRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    response = await service.resume_run(
        user_id=context.user_id,
        agent_run_id=agent_run_id,
        request=resume_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.agent.run.resume",
        resource_type="ai_agent_run",
        resource_id=response.detail.run.id,
        trace_id=response.detail.run.run_id,
    )
    return api_envelope(response.model_dump())


@router.post("/api/admin/agents/runs/{agent_run_id}/cancel")
async def admin_cancel_agent_run(
    request: Request,
    agent_run_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    response = await service.cancel_run(agent_run_id)
    await _record_audit(
        request,
        session,
        context,
        action="ai.agent.run.cancel",
        resource_type="ai_agent_run",
        resource_id=response.detail.run.id,
        trace_id=response.detail.run.run_id,
    )
    return api_envelope(response.model_dump())


@router.get("/api/admin/agents/provider-call-leases")
async def admin_provider_call_leases(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage", "ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    leases = await service.list_provider_call_leases()
    return api_envelope([lease.model_dump() for lease in leases])


@router.post("/api/admin/agents/provider-call-leases/expire-stale")
async def admin_expire_provider_call_leases(
    request: Request,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    response = await service.expire_stale_provider_call_leases()
    await _record_audit(
        request,
        session,
        context,
        action="ai.provider_call_lease.expire_stale",
        resource_id=None,
        trace_id=None,
    )
    return api_envelope(response.model_dump())


@router.post("/api/admin/agents/provider-call-leases/{lease_id}/cancel")
async def admin_cancel_provider_call_lease(
    request: Request,
    lease_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    response: CancelProviderCallLeaseResponse = await service.cancel_provider_call_lease(lease_id)
    await _record_audit(
        request,
        session,
        context,
        action="ai.provider_call_lease.cancel",
        resource_type="ai_provider_call_lease",
        resource_id=response.lease.id,
        trace_id=response.lease.run_id,
    )
    return api_envelope(response.model_dump())


@router.get("/api/agent/runs")
async def agent_runs(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:run")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    runs = await service.list_runs()
    return api_envelope([run.model_dump() for run in runs])


@router.post("/api/agent/runs")
async def agent_create_run(
    create_request: CreateAgentRunRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:run")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    response = await service.create_run(user_id=context.user_id, request=create_request)
    return api_envelope(response.model_dump())


@router.get("/api/agent/runs/{agent_run_id}")
async def agent_run(
    agent_run_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:agents:run")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = AgentApplicationService(AgentRepository(session, context.tenant_id))
    detail = await service.get_run_detail(agent_run_id)
    return api_envelope(detail.model_dump())


async def _record_audit(
    request: Request,
    session: AsyncSession,
    context: TenantContext,
    *,
    action: str,
    resource_type: str = "ai_provider_call_lease",
    resource_id: str | None,
    trace_id: str | None,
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
