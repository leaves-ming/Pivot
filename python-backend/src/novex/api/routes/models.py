from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.application.audit import AuditApplicationService
from pivot.application.model import ModelApplicationService
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.model import ModelRepository

router = APIRouter()


@router.get("/api/admin/models/providers")
async def admin_model_providers(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:models:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ModelApplicationService(ModelRepository(session, context.tenant_id))
    providers = await service.list_providers()
    return api_envelope([provider.model_dump() for provider in providers])


@router.get("/api/admin/models/routes")
async def admin_model_routes(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:models:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ModelApplicationService(ModelRepository(session, context.tenant_id))
    routes = await service.list_routes()
    return api_envelope([route.model_dump() for route in routes])


@router.post("/api/admin/models/mock-call")
async def admin_model_mock_call(
    request: Request,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:models:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ModelApplicationService(ModelRepository(session, context.tenant_id))
    response = await service.mock_call(context)
    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="ai.model.mock_call",
            resource_type="ai_model_profile",
            resource_id=response.response.profile.model_profile_id,
            outcome=AuditOutcome.SUCCESS,
            request_id=getattr(request.state, "request_id", None),
        )
    )
    return api_envelope(response.model_dump())
