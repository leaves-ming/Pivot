from __future__ import annotations

from collections.abc import AsyncGenerator, Callable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.errors import ApiError
from pivot.api.middleware import current_tenant_context
from pivot.application.permission import PermissionApplicationService
from pivot.infrastructure.db import Database
from pivot.infrastructure.repositories.permission import PermissionRepository


def get_tenant_context(request: Request) -> TenantContext:
    return current_tenant_context(request)


def require_auth(
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> TenantContext:
    return context


def require_any_permission(*permissions: str) -> Callable[..., object]:
    async def dependency(
        request: Request,
        context: Annotated[TenantContext, Depends(require_auth)],
    ) -> TenantContext:
        database = _database_or_none(request)
        if database is not None and database.session_factory is not None:
            async with database.session_factory() as session:
                async with session.begin():
                    result = await PermissionApplicationService(
                        PermissionRepository(session, context.tenant_id)
                    ).require_any_permission(context.user_id, permissions)
            if result.allowed:
                return context
            raise ApiError.permission_denied(result.reason or "permission_not_granted")

        if _header_role_allows(context, permissions):
            return context
        raise ApiError.permission_denied("permission_not_granted")

    return dependency


async def request_transaction(request: Request) -> AsyncGenerator[AsyncSession, None]:
    database = _database(request)
    if database.session_factory is None:
        raise ApiError.database_not_configured()
    async with database.session_factory() as session:
        async with session.begin():
            yield session


def _database(request: Request) -> Database:
    database = getattr(request.app.state, "database", None)
    if isinstance(database, Database):
        return database
    raise ApiError.database_not_configured()


def _database_or_none(request: Request) -> Database | None:
    database = getattr(request.app.state, "database", None)
    return database if isinstance(database, Database) else None


def _header_role_allows(context: TenantContext, permissions: tuple[str, ...]) -> bool:
    if "platform_admin" in context.role_codes or "customer_admin" in context.role_codes:
        return True
    return bool(permissions and any(permission in context.role_codes for permission in permissions))
