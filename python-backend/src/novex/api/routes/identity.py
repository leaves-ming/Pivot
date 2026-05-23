from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission, require_auth
from pivot.api.envelope import api_envelope
from pivot.api.errors import ApiError
from pivot.application.audit import AuditApplicationService
from pivot.application.identity import IdentityApplicationError, IdentityApplicationService
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.domain.identity import GitHubCallbackRequest
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.identity import IdentityRepository

router = APIRouter()


@router.get("/api/auth/github/login")
async def github_login(
    request: Request,
    context: Annotated[TenantContext, Depends(require_auth)],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    response = await IdentityApplicationService(
        IdentityRepository(session, context.tenant_id)
    ).create_github_login()
    await _record_identity_audit(
        request,
        session,
        context,
        action="sys.identity.github_login_start",
        resource_type="sys_identity_provider",
        resource_id=response.provider.id,
    )
    return api_envelope(response.model_dump())


@router.get("/api/auth/github/callback")
async def github_callback(
    request: Request,
    context: Annotated[TenantContext, Depends(require_auth)],
    session: Annotated[AsyncSession, Depends(request_transaction)],
    code: str = Query(...),
    state: str = Query(...),
) -> dict[str, object]:
    api_error: ApiError | None = None
    response = None
    try:
        response = await IdentityApplicationService(
            IdentityRepository(session, context.tenant_id)
        ).complete_github_login(
            context.user_id,
            GitHubCallbackRequest(code=code, state=state),
        )
    except IdentityApplicationError as error:
        api_error = _identity_api_error(error)
    if api_error is not None:
        raise api_error
    if response is None:
        raise ApiError.bad_request("invalid_request", "GitHub callback failed")
    await _record_identity_audit(
        request,
        session,
        context,
        action="sys.identity.github_login_callback",
        resource_type="sys_external_account",
        resource_id=response.external_account.id,
    )
    return api_envelope(response.model_dump())


@router.get("/api/auth/github/account")
async def github_account(
    context: Annotated[TenantContext, Depends(require_auth)],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    account = await IdentityApplicationService(
        IdentityRepository(session, context.tenant_id)
    ).github_account(context.user_id)
    return api_envelope(account.model_dump() if account is not None else None)


@router.delete("/api/auth/github/account")
async def github_unlink(
    request: Request,
    context: Annotated[TenantContext, Depends(require_auth)],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    response = await IdentityApplicationService(
        IdentityRepository(session, context.tenant_id)
    ).unlink_github_account(context.user_id)
    await _record_identity_audit(
        request,
        session,
        context,
        action="sys.identity.github_unlink",
        resource_type="sys_external_account",
        resource_id=response.external_account_id,
    )
    return api_envelope(response.model_dump())


def _identity_api_error(error: IdentityApplicationError) -> ApiError:
    if error.code == "not_found":
        return ApiError.not_found(error.code, error.message)
    return ApiError.bad_request(error.code, error.message)


@router.post("/api/admin/identity/mock")
async def admin_identity_mock(
    request: Request,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:dashboard:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    result = await IdentityApplicationService(
        IdentityRepository(session, context.tenant_id)
    ).run_mock_identity_flow(context.user_id)
    await _record_identity_audit(
        request,
        session,
        context,
        action="sys.identity.mock",
        resource_type="sys_identity_provider",
        resource_id=result.provider.id,
    )
    return api_envelope(result.model_dump())


async def _record_identity_audit(
    request: Request,
    session: AsyncSession,
    context: TenantContext,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None,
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
            trace_id=None,
        )
    )
