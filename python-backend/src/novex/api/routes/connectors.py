from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.api.errors import ApiError
from pivot.application.audit import AuditApplicationService
from pivot.application.connectors import ConnectorApplicationService
from pivot.application.permission import PermissionApplicationService
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.domain.connectors import (
    BindFeishuCredentialRequest,
    BindGitHubCredentialRequest,
    CallMcpToolRequest,
    CodeQuestionRequest,
    CommandSandboxRequest,
    CreateMcpServerRequest,
    CreateMediaGenerationRequest,
    EnableMcpServerRequest,
    LexicalSearchRequest,
    ListRepoFilesRequest,
    ReadFileRangeRequest,
    ReadFileRequest,
    ReadNumberedResourceRequest,
    RepoSearchRequest,
    SendFeishuMessageRequest,
    SymbolIndexRequest,
    UpsertFeishuGroupConfigRequest,
)
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.connectors import ConnectorRepository
from pivot.infrastructure.repositories.permission import PermissionRepository

router = APIRouter()


@router.get("/api/admin/connectors/github")
async def admin_github_connector(
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    return api_envelope((await service.github_summary()).model_dump())


@router.get("/api/admin/connectors/github/credential")
async def admin_github_credential(
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    credential = await service.github_credential(context.user_id)
    return api_envelope(credential.model_dump() if credential is not None else None)


@router.post("/api/admin/connectors/github/credential")
async def admin_bind_github_credential(
    request: Request,
    bind_request: BindGitHubCredentialRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    credential = await service.bind_github_credential(
        user_id=context.user_id,
        request=bind_request,
    )
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.connector.github.credential_bind",
        credential.connector_id,
    )
    return api_envelope(credential.model_dump())


@router.get("/api/admin/connectors/github/repos")
async def admin_github_repos(
    request: Request,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    repos = await service.list_github_repos(context.user_id)
    await _record_connector_audit(request, session, context, "ai.connector.github.repo_list", None)
    return api_envelope([repo.model_dump() for repo in repos])


@router.post("/api/admin/connectors/github/repos/search")
async def admin_github_repo_search(
    request: Request,
    search_request: RepoSearchRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    repos = await service.search_github_repos(user_id=context.user_id, request=search_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.connector.github.repo_search",
        None,
    )
    return api_envelope([repo.model_dump() for repo in repos])


@router.post("/api/admin/connectors/github/repos/files")
async def admin_github_list_repo_files(
    request: Request,
    files_request: ListRepoFilesRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    files = await service.list_github_repo_files(user_id=context.user_id, request=files_request)
    await _record_connector_audit(request, session, context, "ai.connector.github.repo_files", None)
    return api_envelope([file.model_dump() for file in files])


@router.post("/api/admin/connectors/github/read-file")
async def admin_github_read_file(
    request: Request,
    file_request: ReadFileRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    file = await service.read_github_file(user_id=context.user_id, request=file_request)
    await _record_connector_audit(request, session, context, "ai.connector.github.file_read", None)
    return api_envelope(file.model_dump())


@router.post("/api/admin/connectors/github/repos/lexical-search")
async def admin_github_lexical_search(
    request: Request,
    search_request: LexicalSearchRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    hits = await service.lexical_search(user_id=context.user_id, request=search_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.connector.github.lexical_search",
        None,
    )
    return api_envelope([hit.model_dump() for hit in hits])


@router.post("/api/admin/connectors/github/read-range")
async def admin_github_read_range(
    request: Request,
    range_request: ReadFileRangeRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    file_range = await service.read_github_file_range(
        user_id=context.user_id,
        request=range_request,
    )
    await _record_connector_audit(request, session, context, "ai.connector.github.range_read", None)
    return api_envelope(file_range.model_dump())


@router.post("/api/admin/connectors/github/symbol-index")
async def admin_github_symbol_index(
    request: Request,
    index_request: SymbolIndexRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    symbols = await service.symbol_index(user_id=context.user_id, request=index_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.connector.github.symbol_index",
        None,
    )
    return api_envelope([symbol.model_dump() for symbol in symbols])


@router.post("/api/admin/connectors/github/command-sandbox")
async def admin_github_command_sandbox(
    request: Request,
    sandbox_request: CommandSandboxRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    decision = await service.command_sandbox(user_id=context.user_id, request=sandbox_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.connector.github.command_sandbox",
        None,
    )
    return api_envelope(decision.model_dump())


@router.post("/api/admin/connectors/github/code-question-prompt")
async def admin_github_code_question_prompt(
    request: Request,
    prompt_request: CodeQuestionRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    prompt = await service.code_question_prompt(user_id=context.user_id, request=prompt_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.connector.github.code_question_prompt",
        None,
    )
    return api_envelope(prompt.model_dump())


@router.post("/api/admin/connectors/github/issues/read")
async def admin_github_read_issue(
    request: Request,
    issue_request: ReadNumberedResourceRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    issue = await service.read_github_issue(user_id=context.user_id, request=issue_request)
    await _record_connector_audit(request, session, context, "ai.connector.github.issue_read", None)
    return api_envelope(issue.model_dump())


@router.post("/api/admin/connectors/github/pulls/read")
async def admin_github_read_pull_request(
    request: Request,
    pull_request: ReadNumberedResourceRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:github"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    result = await service.read_github_pull_request(
        user_id=context.user_id,
        request=pull_request,
    )
    await _record_connector_audit(request, session, context, "ai.connector.github.pull_read", None)
    return api_envelope(result.model_dump())


@router.get("/api/admin/connectors/feishu")
async def admin_feishu_connector(
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:feishu"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    return api_envelope((await service.feishu_summary()).model_dump())


@router.get("/api/admin/connectors/feishu/credential")
async def admin_feishu_credential(
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:feishu"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    credential = await service.feishu_credential()
    return api_envelope(credential.model_dump() if credential is not None else None)


@router.post("/api/admin/connectors/feishu/credential")
async def admin_bind_feishu_credential(
    request: Request,
    bind_request: BindFeishuCredentialRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:feishu"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    credential = await service.bind_feishu_credential(
        user_id=context.user_id,
        request=bind_request,
    )
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.connector.feishu.credential_bind",
        credential.connector_id,
    )
    return api_envelope(credential.model_dump())


@router.get("/api/admin/connectors/feishu/groups")
async def admin_feishu_groups(
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:feishu"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    groups = await service.list_feishu_groups()
    return api_envelope([group.model_dump() for group in groups])


@router.post("/api/admin/connectors/feishu/groups")
async def admin_upsert_feishu_group(
    request: Request,
    group_request: UpsertFeishuGroupConfigRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:feishu"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    group = await service.upsert_feishu_group(group_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.connector.feishu.group_upsert",
        group.connector_id,
    )
    return api_envelope(group.model_dump())


@router.post("/api/admin/connectors/feishu/send-message")
async def admin_send_feishu_message(
    request: Request,
    message_request: SendFeishuMessageRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:connectors:feishu"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    response = await service.send_feishu_message(message_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.connector.feishu.message_send",
        None,
    )
    return api_envelope(response.model_dump())


@router.get("/api/admin/mcp/servers")
async def admin_mcp_servers(
    context: Annotated[TenantContext, Depends(require_any_permission("ai:mcp:manage"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    servers = await service.list_mcp_servers()
    return api_envelope([server.model_dump() for server in servers])


@router.post("/api/admin/mcp/servers")
async def admin_create_mcp_server(
    request: Request,
    create_request: CreateMcpServerRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:mcp:manage"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    server = await service.create_mcp_server(user_id=context.user_id, request=create_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.mcp.server.create",
        server.id,
        resource_type="ai_mcp_server",
    )
    return api_envelope(server.model_dump())


@router.post("/api/admin/mcp/servers/{server_id}/enable")
async def admin_enable_mcp_server(
    request: Request,
    server_id: str,
    enable_request: EnableMcpServerRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:mcp:manage"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    server = await service.enable_mcp_server(server_id=server_id, request=enable_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.mcp.server.enable",
        server.id,
        resource_type="ai_mcp_server",
    )
    return api_envelope(server.model_dump())


@router.post("/api/admin/mcp/servers/{server_id}/discover")
async def admin_discover_mcp_tools(
    request: Request,
    server_id: str,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:mcp:manage"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    tools = await service.discover_mcp_tools(server_id)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.mcp.tools.discover",
        server_id,
        resource_type="ai_mcp_server",
    )
    return api_envelope([tool.model_dump() for tool in tools])


@router.get("/api/admin/mcp/tools")
async def admin_mcp_tools(
    context: Annotated[TenantContext, Depends(require_any_permission("ai:mcp:manage"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    tools = await service.list_mcp_tools()
    return api_envelope([tool.model_dump() for tool in tools])


@router.post("/api/admin/mcp/tools/{mcp_tool_id}/call")
async def admin_call_mcp_tool(
    request: Request,
    mcp_tool_id: str,
    call_request: CallMcpToolRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:mcp:manage"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    permission_code = await service.mcp_tool_permission(mcp_tool_id)
    permission = await PermissionApplicationService(
        PermissionRepository(session, context.tenant_id)
    ).require_any_permission(context.user_id, (permission_code,))
    if not permission.allowed:
        raise ApiError.permission_denied(permission.reason or "permission_not_granted")
    response = await service.call_mcp_tool(
        user_id=context.user_id,
        mcp_tool_id=mcp_tool_id,
        request=call_request,
    )
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.mcp.tool.call",
        response.result.tool_call_id,
        resource_type="ai_tool_call",
    )
    return api_envelope(response.model_dump())


@router.get("/api/admin/media/jobs")
async def admin_media_jobs(
    context: Annotated[TenantContext, Depends(require_any_permission("ai:tools:manage"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    jobs = await service.list_media_jobs()
    return api_envelope([job.model_dump() for job in jobs])


@router.post("/api/admin/media/generate-image")
async def admin_generate_media_image(
    request: Request,
    media_request: CreateMediaGenerationRequest,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:tools:manage"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    permission = await PermissionApplicationService(
        PermissionRepository(session, context.tenant_id)
    ).require_any_permission(context.user_id, ("ai:tool:media_generate",))
    if not permission.allowed:
        raise ApiError.permission_denied(permission.reason or "permission_not_granted")
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    response = await service.generate_media_image(user_id=context.user_id, request=media_request)
    await _record_connector_audit(
        request,
        session,
        context,
        "ai.media.generate_image",
        response.job.id,
        resource_type="ai_media_job",
    )
    return api_envelope(response.model_dump())


@router.get("/api/admin/media/assets/{asset_id}/preview")
async def admin_media_asset_preview(
    asset_id: str,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:tools:manage"))],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> Response:
    service = ConnectorApplicationService(ConnectorRepository(session, context.tenant_id))
    preview = await service.media_asset_preview(asset_id)
    return Response(
        content=preview.content,
        media_type=preview.mime_type,
        headers={"Cache-Control": "no-store"},
    )


async def _record_connector_audit(
    request: Request,
    session: AsyncSession,
    context: TenantContext,
    action: str,
    resource_id: str | None,
    resource_type: str = "ai_connector",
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
