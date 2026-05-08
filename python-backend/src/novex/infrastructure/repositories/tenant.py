from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.tenant import TenantSummary
from pivot.infrastructure.repositories.base import Repository


class TenantRepository(Repository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def list_tenants(self) -> list[TenantSummary]:
        result = await self.session.execute(
            text(
                """
                SELECT id::text AS id, code, name, status
                FROM sys_tenant
                ORDER BY created_at DESC
                LIMIT 100
                """
            )
        )
        return [TenantSummary.model_validate(dict(row)) for row in result.mappings().all()]
