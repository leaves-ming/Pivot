from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.api.errors import ApiError
from pivot.application.audit import AuditApplicationService
from pivot.application.permission import PermissionApplicationService
from pivot.application.tooling import ToolingApplicationService
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.domain.tooling import (
    CreateToolRequest,
    EnableToolRequest,
    ExecuteToolRequest,
    UpdateToolRequest,
)
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.permission import PermissionRepository
from pivot.infrastructure.repositories.tooling import ToolingRepository

router = APIRouter()


@router.get("/api/admin/tools")
async def admin_tools(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:tools:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ToolingApplicationService(ToolingRepository(session, context.tenant_id))
    tools = await service.list_tools()
    return api_envelope([tool.model_dump() for tool in tools])


@router.get("/api/admin/tools/calls")
async def admin_tool_calls(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:tools:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ToolingApplicationService(ToolingRepository(session, context.tenant_id))
    calls = await service.list_tool_calls()
    return api_envelope([call.model_dump() for call in calls])


@router.get("/api/admin/tools/{tool_id}")
async def admin_tool(
    tool_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:tools:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ToolingApplicationService(ToolingRepository(session, context.tenant_id))
    tool = await service.tool_by_id(tool_id)
    return api_envelope(tool.model_dump())


@router.post("/api/admin/tools")
async def admin_create_tool(
    request: Request,
    create_request: CreateToolRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:tools:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ToolingApplicationService(ToolingRepository(session, context.tenant_id))
    tool = await service.create_tool(create_request)
    await _record_audit(
        request,
        session,
        context,
        action="ai.tool.create",
        resource_type="ai_tool",
        resource_id=tool.id,
    )
    return api_envelope(tool.model_dump())


@router.patch("/api/admin/tools/{tool_id}")
async def admin_update_tool(
    request: Request,
    tool_id: str,
    update_request: UpdateToolRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:tools:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ToolingApplicationService(ToolingRepository(session, context.tenant_id))
    tool = await service.update_tool(tool_id, update_request)
    await _record_audit(
        request,
        session,
        context,
        action="ai.tool.update",
        resource_type="ai_tool",
        resource_id=tool.id,
    )
    return api_envelope(tool.model_dump())


@router.post("/api/admin/tools/{tool_id}/enable")
async def admin_enable_tool(
    request: Request,
    tool_id: str,
    enable_request: EnableToolRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:tools:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ToolingApplicationService(ToolingRepository(session, context.tenant_id))
    tool = await service.enable_tool(tool_id, enable_request.enabled)
    await _record_audit(
        request,
        session,
        context,
        action="ai.tool.enable",
        resource_type="ai_tool",
        resource_id=tool.id,
    )
    return api_envelope(tool.model_dump())


@router.post("/api/admin/tools/{tool_id}/execute")
async def admin_execute_tool(
    request: Request,
    tool_id: str,
    execute_request: ExecuteToolRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:tools:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ToolingApplicationService(ToolingRepository(session, context.tenant_id))
    tool = await service.tool_by_id(tool_id)
    permission = await PermissionApplicationService(
        PermissionRepository(session, context.tenant_id)
    ).require_any_permission(context.user_id, (tool.permission_code,))
    if not permission.allowed:
        raise ApiError.permission_denied(permission.reason or "permission_not_granted")

    response = await service.execute_tool(
        user_id=context.user_id,
        tool_id=tool_id,
        request=execute_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.tool.execute",
        resource_type="ai_tool_call",
        resource_id=response.tool_call.id,
    )
    return api_envelope(response.model_dump())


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
