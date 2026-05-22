from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.application.tenant import TenantApplicationService
from pivot.infrastructure.repositories.tenant import TenantRepository

router = APIRouter()


@router.get("/api/admin/tenants")
async def admin_tenants(
    _context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:dashboard:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    tenants = await TenantApplicationService(TenantRepository(session)).list_tenants()
    return api_envelope([tenant.model_dump() for tenant in tenants])
