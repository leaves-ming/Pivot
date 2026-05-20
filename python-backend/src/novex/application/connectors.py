from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from html import escape
from typing import Any

from pivot.domain.connectors import (
    BindFeishuCredentialRequest,
    BindGitHubCredentialRequest,
    CallMcpToolRequest,
    CallMcpToolResponse,
    CodeQuestionPrompt,
    CodeQuestionRequest,
    CommandSandboxDecision,
    CommandSandboxRequest,
    ConnectorCredentialSummary,
    CreateMcpServerRequest,
    CreateMediaGenerationRequest,
    CreateMediaGenerationResponse,
    EnableMcpServerRequest,
    FeishuConnectorSummary,
    FeishuGroupConfig,
    GitHubConnectorSummary,
    GitHubFileContent,
    GitHubFileRange,
    GitHubIssueSummary,
    GitHubPullRequestSummary,
    GitHubRepoFileSummary,
    GitHubRepoSummary,
    LexicalSearchHit,
    LexicalSearchRequest,
    ListRepoFilesRequest,
    McpServerSummary,
    McpToolCallContext,
    McpToolCallResult,
    McpToolSummary,
    MediaAssetPreview,
    MediaJobSummary,
    ReadFileRangeRequest,
    ReadFileRequest,
    ReadNumberedResourceRequest,
    RepoSearchRequest,
    SendFeishuMessageRequest,
    SendFeishuMessageResponse,
    SymbolIndexEntry,
    SymbolIndexRequest,
    UpsertFeishuGroupConfigRequest,
)
from pivot.infrastructure.repositories.connectors import ConnectorRepository

GITHUB_DEFAULT_TOKEN = "ghp_pivot_demo_connector_token"
GITHUB_TOKEN_KEY = "github.connector.user_token"
GITHUB_READ_SCOPES = ["repo:read", "read:org"]
FEISHU_DEFAULT_APP_ID = "cli_pivot_demo_app"
FEISHU_DEFAULT_APP_SECRET = "pivot_demo_feishu_secret"
FEISHU_CREDENTIAL_KEY = "feishu.connector.app_credential"
FEISHU_SCOPES = ["im:message:send"]


class ConnectorNotFoundError(Exception):
    def __init__(self, resource: str) -> None:
        super().__init__(resource)
        self.resource = resource


class ConnectorCredentialNotBoundError(Exception):
    pass


class ConnectorInvalidRequestError(Exception):
    pass


class McpNotFoundError(Exception):
    def __init__(self, resource: str) -> None:
        super().__init__(resource)
        self.resource = resource


class McpInvalidRequestError(Exception):
    pass


class MediaNotFoundError(Exception):
    def __init__(self, resource: str) -> None:
        super().__init__(resource)
        self.resource = resource


class MediaInvalidRequestError(Exception):
    pass


@dataclass(frozen=True)
class _MockFile:
    path: str
    content: str


@dataclass(frozen=True)
class _MockIssue:
    number: int
    title: str
    state: str
    body: str


@dataclass(frozen=True)
class _MockPullRequest(_MockIssue):
    base: str
    head: str


@dataclass(frozen=True)
class _MockRepo:
    full_name: str
    private: bool
    default_branch: str
    description: str
    files: tuple[_MockFile, ...]
    issues: tuple[_MockIssue, ...]
    pull_requests: tuple[_MockPullRequest, ...]


class ConnectorApplicationService:
    def __init__(self, repository: ConnectorRepository) -> None:
        self.repository = repository

    async def github_summary(self) -> GitHubConnectorSummary:
        summary = await self.repository.github_summary()
        if summary is None:
            raise ConnectorNotFoundError("GitHub connector")
        return summary

    async def github_credential(self, user_id: str) -> ConnectorCredentialSummary | None:
        connector = await self.github_summary()
        return await self.repository.github_credential(connector_id=connector.id, user_id=user_id)

    async def bind_github_credential(
        self,
        *,
        user_id: str,
        request: BindGitHubCredentialRequest,
    ) -> ConnectorCredentialSummary:
        connector = await self.github_summary()
        token = _optional_text(request.token) or GITHUB_DEFAULT_TOKEN
        auth_type = request.auth_type or "user_token"
        if auth_type not in {"user_token", "github_app"}:
            raise ConnectorInvalidRequestError(f"unsupported auth_type: {auth_type}")
        scopes = _normalize_github_scopes(request.scopes)
        secret_id = await self.repository.create_secret(
            scope_type="user",
            scope_id=user_id,
            key_name=GITHUB_TOKEN_KEY,
            plaintext=token,
            created_by=user_id,
        )
        credential_id = await self.repository.upsert_credential(
            connector_id=connector.id,
            scope_type="user",
            scope_id=user_id,
            auth_type=auth_type,
            secret_ref=secret_id,
            scopes=scopes,
        )
        credential = await self.repository.credential_by_id(credential_id)
        if credential is None:
            raise ConnectorNotFoundError("GitHub connector credential")
        return credential

    async def list_github_repos(self, user_id: str) -> list[GitHubRepoSummary]:
        await self._require_github_credential(user_id)
        return [_repo_summary(repo) for repo in _mock_repos()]

    async def search_github_repos(
        self,
        *,
        user_id: str,
        request: RepoSearchRequest,
    ) -> list[GitHubRepoSummary]:
        await self._require_github_credential(user_id)
        query = _required_text(request.query, "query").lower()
        return [
            _repo_summary(repo)
            for repo in _mock_repos()
            if query in repo.full_name.lower() or query in repo.description.lower()
        ]

    async def list_github_repo_files(
        self,
        *,
        user_id: str,
        request: ListRepoFilesRequest,
    ) -> list[GitHubRepoFileSummary]:
        await self._require_github_credential(user_id)
        repo = _find_repo(request.repo)
        reference = request.reference or repo.default_branch
        return [
            GitHubRepoFileSummary(
                repo=repo.full_name,
                path=file.path,
                reference=reference,
                size_bytes=len(file.content),
                language=_language_for_path(file.path),
            )
            for file in repo.files
        ]

    async def read_github_file(
        self,
        *,
        user_id: str,
        request: ReadFileRequest,
    ) -> GitHubFileContent:
        await self._require_github_credential(user_id)
        repo = _find_repo(request.repo)
        path = _required_text(request.path, "path")
        file = next((candidate for candidate in repo.files if candidate.path == path), None)
        if file is None:
            raise ConnectorNotFoundError("GitHub file")
        return GitHubFileContent(
            repo=repo.full_name,
            path=path,
            reference=request.reference or repo.default_branch,
            content=file.content,
        )

    async def lexical_search(
        self,
        *,
        user_id: str,
        request: LexicalSearchRequest,
    ) -> list[LexicalSearchHit]:
        await self._require_github_credential(user_id)
        repo = _find_repo(request.repo)
        query = _required_text(request.query, "query").lower()
        prefix = request.path_prefix or ""
        limit = max(1, min(request.limit or 20, 100))
        hits: list[LexicalSearchHit] = []
        for file in repo.files:
            if prefix and not file.path.startswith(prefix):
                continue
            for index, line in enumerate(file.content.splitlines(), start=1):
                normalized = line.lower()
                if query in normalized:
                    hits.append(
                        LexicalSearchHit(
                            repo=repo.full_name,
                            path=file.path,
                            line_number=index,
                            line=line,
                            score=len(query) / max(len(normalized), len(query)),
                        )
                    )
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return hits[:limit]

    async def read_github_file_range(
        self,
        *,
        user_id: str,
        request: ReadFileRangeRequest,
    ) -> GitHubFileRange:
        await self._require_github_credential(user_id)
        repo = _find_repo(request.repo)
        path = _required_text(request.path, "path")
        if request.start_line <= 0 or request.end_line < request.start_line:
            raise ConnectorInvalidRequestError(
                "line range must be 1-based and end_line must be >= start_line"
            )
        file = next((candidate for candidate in repo.files if candidate.path == path), None)
        if file is None:
            raise ConnectorNotFoundError("GitHub file")
        lines = [
            line
            for index, line in enumerate(file.content.splitlines(), start=1)
            if request.start_line <= index <= request.end_line
        ]
        return GitHubFileRange(
            repo=repo.full_name,
            path=path,
            reference=request.reference or repo.default_branch,
            start_line=request.start_line,
            end_line=request.end_line,
            content="\n".join(lines),
        )

    async def symbol_index(
        self,
        *,
        user_id: str,
        request: SymbolIndexRequest,
    ) -> list[SymbolIndexEntry]:
        await self._require_github_credential(user_id)
        repo = _find_repo(request.repo)
        symbols: list[SymbolIndexEntry] = []
        for file in repo.files:
            for index, line in enumerate(file.content.splitlines(), start=1):
                symbol = _symbol_from_line(line)
                if symbol is not None:
                    kind, name = symbol
                    symbols.append(
                        SymbolIndexEntry(
                            repo=repo.full_name,
                            path=file.path,
                            symbol=name,
                            kind=kind,
                            line_number=index,
                        )
                    )
        return symbols

    async def command_sandbox(
        self,
        *,
        user_id: str,
        request: CommandSandboxRequest,
    ) -> CommandSandboxDecision:
        await self._require_github_credential(user_id)
        if not request.command:
            raise ConnectorInvalidRequestError("command must not be empty")
        command = " ".join(request.command).lower()
        allowed = False
        requires_approval = True
        reason = "read-only command requires approval before execution"
        if _contains_write_command(command):
            reason = "automatic code modification and destructive commands are disabled"
        elif request.approved is True:
            allowed = True
            requires_approval = False
            reason = "approved read-only sandbox command"
        return CommandSandboxDecision(
            allowed=allowed,
            requires_approval=requires_approval,
            reason=reason,
            policy={
                "automatic_code_changes": "disabled",
                "unapproved_command_execution": "disabled",
                "network": "disabled",
                "filesystem": "read_only",
            },
        )

    async def code_question_prompt(
        self,
        *,
        user_id: str,
        request: CodeQuestionRequest,
    ) -> CodeQuestionPrompt:
        await self._require_github_credential(user_id)
        repo = _find_repo(request.repo)
        question = _required_text(request.question, "question")
        requested_paths = request.paths or [file.path for file in repo.files[:3]]
        context_files: list[str] = []
        context_blocks: list[str] = []
        for path in requested_paths[:5]:
            file = next((candidate for candidate in repo.files if candidate.path == path), None)
            if file is not None:
                context_files.append(file.path)
                context_blocks.append(f"FILE {file.path}\n{file.content}")
        context_text = "\n\n".join(context_blocks)
        return CodeQuestionPrompt(
            repo=repo.full_name,
            question=question,
            prompt=(
                "Answer the code question using only the repository context. "
                "Do not edit files or run commands without approval.\n"
                f"Question: {question}\n\n{context_text}"
            ),
            context_files=context_files,
            safety={
                "auto_edit": False,
                "unapproved_commands": False,
                "citation_required": True,
            },
        )

    async def read_github_issue(
        self,
        *,
        user_id: str,
        request: ReadNumberedResourceRequest,
    ) -> GitHubIssueSummary:
        await self._require_github_credential(user_id)
        repo = _find_repo(request.repo)
        issue = next(
            (candidate for candidate in repo.issues if candidate.number == request.number),
            None,
        )
        if issue is None:
            raise ConnectorNotFoundError("GitHub issue")
        return GitHubIssueSummary(
            repo=repo.full_name,
            number=issue.number,
            title=issue.title,
            state=issue.state,
            body=issue.body,
        )

    async def read_github_pull_request(
        self,
        *,
        user_id: str,
        request: ReadNumberedResourceRequest,
    ) -> GitHubPullRequestSummary:
        await self._require_github_credential(user_id)
        repo = _find_repo(request.repo)
        pull_request = next(
            (candidate for candidate in repo.pull_requests if candidate.number == request.number),
            None,
        )
        if pull_request is None:
            raise ConnectorNotFoundError("GitHub pull request")
        return GitHubPullRequestSummary(
            repo=repo.full_name,
            number=pull_request.number,
            title=pull_request.title,
            state=pull_request.state,
            body=pull_request.body,
            base=pull_request.base,
            head=pull_request.head,
        )

    async def feishu_summary(self) -> FeishuConnectorSummary:
        summary = await self.repository.feishu_summary()
        if summary is None:
            raise ConnectorNotFoundError("Feishu connector")
        return summary

    async def feishu_credential(self) -> ConnectorCredentialSummary | None:
        connector = await self.feishu_summary()
        return await self.repository.feishu_credential(connector_id=connector.id)

    async def bind_feishu_credential(
        self,
        *,
        user_id: str,
        request: BindFeishuCredentialRequest,
    ) -> ConnectorCredentialSummary:
        connector = await self.feishu_summary()
        app_id = _optional_text(request.app_id) or FEISHU_DEFAULT_APP_ID
        app_secret = _optional_text(request.app_secret) or FEISHU_DEFAULT_APP_SECRET
        scopes = _normalize_feishu_scopes(request.scopes)
        secret_id = await self.repository.create_secret(
            scope_type="tenant",
            scope_id=self.repository.require_tenant_guard().tenant_id,
            key_name=FEISHU_CREDENTIAL_KEY,
            plaintext=f'{{"app_id":"{app_id}","app_secret":"{app_secret}"}}',
            created_by=user_id,
        )
        credential_id = await self.repository.upsert_credential(
            connector_id=connector.id,
            scope_type="tenant",
            scope_id=self.repository.require_tenant_guard().tenant_id,
            auth_type="app_credential",
            secret_ref=secret_id,
            scopes=scopes,
        )
        credential = await self.repository.credential_by_id(credential_id)
        if credential is None:
            raise ConnectorNotFoundError("Feishu connector credential")
        return credential

    async def list_feishu_groups(self) -> list[FeishuGroupConfig]:
        connector = await self.feishu_summary()
        return await self.repository.list_feishu_groups(connector_id=connector.id)

    async def upsert_feishu_group(
        self,
        request: UpsertFeishuGroupConfigRequest,
    ) -> FeishuGroupConfig:
        connector = await self.feishu_summary()
        name = _required_text(request.name, "name")
        chat_id = _required_text(request.chat_id, "chat_id")
        group_id = await self.repository.upsert_feishu_group(
            connector_id=connector.id,
            name=name,
            chat_id=chat_id,
            message_template=request.message_template or "{{message}}",
            enabled=True if request.enabled is None else request.enabled,
            metadata=request.metadata or {},
        )
        group = await self.repository.feishu_group_by_id(group_id)
        if group is None:
            raise ConnectorNotFoundError("Feishu group config")
        return group

    async def send_feishu_message(
        self,
        request: SendFeishuMessageRequest,
    ) -> SendFeishuMessageResponse:
        await self._require_feishu_credential()
        tool = await self.repository.feishu_tool()
        if tool is None:
            raise ConnectorNotFoundError("Feishu notify tool")
        message = _required_text(request.message, "message")
        title = _optional_text(request.title) or "Training notification"
        chat_id = _optional_text(request.chat_id) or await self._default_feishu_chat_id()
        metadata = request.metadata or {}
        started = time.monotonic()
        input_value = {
            "title": title,
            "message": message,
            "chat_id": chat_id,
            "task_id": request.task_id,
            "user_id": request.user_id,
        }
        risk = _risk_result(tool.risk_level, tool.approval_policy, request.approved_by)
        if (
            _requires_approval(tool.risk_level, tool.approval_policy)
            and request.approved_by is None
        ):
            call_id = await self.repository.insert_tool_call(
                tool_id=tool.id,
                status="waiting_approval",
                input=input_value,
                output={},
                risk_result=risk,
                approved_by=None,
                latency_ms=None,
                error_message="approval required",
                metadata=metadata,
            )
            return SendFeishuMessageResponse(
                delivery_id=f"pending-feishu-{call_id}",
                status="waiting_approval",
                chat_id=chat_id,
                message=message,
                tool_call_id=call_id,
                notification_id=None,
                approval_required=True,
            )

        delivery_id = f"mock-feishu-{uuid.uuid4()}"
        notification_id = None
        if request.task_id and request.user_id:
            notification_id = await self.repository.upsert_training_notification(
                task_id=request.task_id,
                user_id=request.user_id,
                chat_id=chat_id,
                title=title,
                message=message,
                delivery_id=delivery_id,
            )
        output = {
            "delivery_id": delivery_id,
            "status": "mock_delivered",
            "chat_id": chat_id,
            "message": message,
            "notification_id": notification_id,
            "approval_required": False,
        }
        call_id = await self.repository.insert_tool_call(
            tool_id=tool.id,
            status="succeeded",
            input=input_value,
            output=output,
            risk_result=risk,
            approved_by=request.approved_by,
            latency_ms=int((time.monotonic() - started) * 1000),
            error_message=None,
            metadata=metadata,
        )
        return SendFeishuMessageResponse(
            delivery_id=delivery_id,
            status="mock_delivered",
            chat_id=chat_id,
            message=message,
            tool_call_id=call_id,
            notification_id=notification_id,
            approval_required=False,
        )

    async def _require_github_credential(self, user_id: str) -> ConnectorCredentialSummary:
        credential = await self.github_credential(user_id)
        if credential is None:
            raise ConnectorCredentialNotBoundError()
        return credential

    async def _require_feishu_credential(self) -> ConnectorCredentialSummary:
        credential = await self.feishu_credential()
        if credential is None:
            raise ConnectorCredentialNotBoundError()
        return credential

    async def _default_feishu_chat_id(self) -> str:
        chat_id = await self.repository.default_feishu_chat_id()
        if chat_id is None:
            raise ConnectorNotFoundError("enabled Feishu group config")
        return chat_id

    async def list_mcp_servers(self) -> list[McpServerSummary]:
        return await self.repository.list_mcp_servers()

    async def create_mcp_server(
        self,
        *,
        user_id: str,
        request: CreateMcpServerRequest,
    ) -> McpServerSummary:
        name = _required_mcp_text(request.name, "name")
        endpoint = _required_mcp_text(request.endpoint, "endpoint")
        if not endpoint.startswith(("http://", "https://")):
            raise McpInvalidRequestError("endpoint must start with http:// or https://")
        secret_ref = None
        secret = _optional_text(request.secret)
        if secret is not None:
            secret_ref = await self.repository.create_secret(
                scope_type="tenant",
                scope_id=self.repository.require_tenant_guard().tenant_id,
                key_name=f"mcp.{_normalize_code(name)}.secret",
                plaintext=secret,
                created_by=user_id,
            )
        server_id = await self.repository.insert_mcp_server(
            name=name,
            endpoint=endpoint,
            secret_ref=secret_ref,
            enabled=True if request.enabled is None else request.enabled,
        )
        return await self._mcp_server_by_id(server_id)

    async def enable_mcp_server(
        self,
        *,
        server_id: str,
        request: EnableMcpServerRequest,
    ) -> McpServerSummary:
        updated = await self.repository.enable_mcp_server(
            server_id=server_id,
            enabled=request.enabled,
        )
        if not updated:
            raise McpNotFoundError("MCP server")
        return await self._mcp_server_by_id(server_id)

    async def discover_mcp_tools(self, server_id: str) -> list[McpToolSummary]:
        server = await self._mcp_server_by_id(server_id)
        if not server.enabled:
            raise McpInvalidRequestError("MCP server is disabled")
        for tool in _mock_discovered_mcp_tools():
            mcp_tool_id = await self.repository.upsert_mcp_tool(
                server_id=server.id,
                name=tool["name"],
                schema=tool["schema"],
            )
            await self.repository.upsert_mcp_registry_tool(
                server=server,
                mcp_tool_id=mcp_tool_id,
                tool_name=tool["name"],
                schema=tool["schema"],
            )
        return await self.repository.list_mcp_tools()

    async def list_mcp_tools(self) -> list[McpToolSummary]:
        return await self.repository.list_mcp_tools()

    async def mcp_tool_permission(self, mcp_tool_id: str) -> str:
        permission = await self.repository.mcp_tool_permission(mcp_tool_id)
        if permission is None:
            raise McpNotFoundError("MCP tool registry binding")
        return permission

    async def call_mcp_tool(
        self,
        *,
        user_id: str,
        mcp_tool_id: str,
        request: CallMcpToolRequest,
    ) -> CallMcpToolResponse:
        context = await self.repository.mcp_tool_call_context(mcp_tool_id)
        if context is None:
            raise McpNotFoundError("MCP tool")
        started = time.monotonic()
        output = _mcp_proxy_output(context, request.input, user_id)
        _validate_mcp_output_shape(context.output_schema, output)
        risk_result = {
            "risk_level": context.risk_level,
            "approval_policy": context.approval_policy,
            "approval_required": False,
            "approved": request.approved_by is not None,
            "approved_by": request.approved_by,
        }
        tool_call_id = await self.repository.insert_tool_call(
            tool_id=context.tool_id,
            status="succeeded",
            input=request.input,
            output=output,
            risk_result=risk_result,
            approved_by=None,
            latency_ms=int((time.monotonic() - started) * 1000),
            error_message=None,
            metadata={
                "executor": "mcp_gateway",
                "mcp_tool_id": context.mcp_tool_id,
                "mcp_tool_name": context.mcp_tool_name,
                "server_name": context.server_name,
                "permission_code": context.permission_code,
            },
        )
        return CallMcpToolResponse(
            result=McpToolCallResult(
                status="succeeded",
                output=output,
                tool_call_id=tool_call_id,
            ),
            output=output,
        )

    async def list_media_jobs(self) -> list[MediaJobSummary]:
        return await self.repository.list_media_jobs()

    async def generate_media_image(
        self,
        *,
        user_id: str,
        request: CreateMediaGenerationRequest,
    ) -> CreateMediaGenerationResponse:
        prompt = _required_media_text(request.prompt, "prompt")
        size = _normalize_size(request.size)
        width, height = _parse_size(size)
        style = _optional_text(request.style) or "training illustration"
        metadata = request.metadata or {}
        tool = await self.repository.media_tool()
        if tool is None:
            raise MediaNotFoundError("media generation tool")
        if not tool.enabled:
            raise MediaInvalidRequestError("media generation tool is disabled")
        model = await self.repository.media_model_route()
        if model is None:
            raise MediaNotFoundError("media model route")
        started = time.monotonic()
        policy_result = {
            "provider": model.provider_type,
            "status": "allowed",
            "risk_level": tool.risk_level,
            "approval_policy": tool.approval_policy,
            "content_policy": {"prompt_checked": True, "blocked": False},
        }
        tool_call_input = {
            "prompt": prompt,
            "size": size,
            "style": style,
            "negative_prompt": request.negative_prompt,
        }
        tool_call_id = await self.repository.insert_media_tool_call(
            tool_id=tool.id,
            user_id=user_id,
            tool_code=tool.code,
            tool_name=tool.name,
            permission_code=tool.permission_code,
            input=tool_call_input,
            policy_result=policy_result,
            metadata=metadata,
        )
        media_job_id = await self.repository.insert_media_job(
            tool_call_id=tool_call_id,
            model_profile_id=model.model_profile_id,
            prompt=prompt,
            policy_result=policy_result,
            metadata=metadata,
        )
        scheduler_job_id = await self.repository.enqueue_media_job(
            media_job_id=media_job_id,
            tool_call_id=tool_call_id,
        )
        await self.repository.mark_media_job_running(media_job_id)
        svg = _render_mock_svg(prompt, style, width, height, model.model_name)
        asset_id = await self.repository.insert_media_asset(
            media_job_id=media_job_id,
            prompt=prompt,
            style=style,
            size=size,
            model=model,
            svg=svg,
        )
        latency_ms = int((time.monotonic() - started) * 1000)
        output = {
            "job_id": media_job_id,
            "asset_id": asset_id,
            "preview_url": _media_preview_url(asset_id),
            "status": "succeeded",
            "mime_type": "image/svg+xml",
            "provider_runtime": "mock",
            "provider_fallback_reason": "python_backend_deterministic_media",
            "provider_asset_uri": None,
            "model": {
                "provider_type": model.provider_type,
                "deployment_id": model.deployment_id,
                "model_profile_id": model.model_profile_id,
                "model_name": model.model_name,
            },
        }
        await self.repository.mark_media_job_succeeded(media_job_id, asset_id, latency_ms)
        await self.repository.mark_scheduler_job_succeeded(scheduler_job_id, output)
        await self.repository.record_media_model_usage(
            model=model,
            prompt=prompt,
            latency_ms=latency_ms,
        )
        await self.repository.finish_media_tool_call(tool_call_id, output, latency_ms)
        job = await self.repository.media_job_by_id(media_job_id)
        if job is None:
            raise MediaNotFoundError("media job")
        return CreateMediaGenerationResponse(job=job)

    async def media_asset_preview(self, asset_id: str) -> MediaAssetPreview:
        preview = await self.repository.media_asset_preview(asset_id)
        if preview is None:
            raise MediaNotFoundError("media asset")
        if not preview.content:
            raise MediaInvalidRequestError("asset has no preview")
        return preview

    async def _mcp_server_by_id(self, server_id: str) -> McpServerSummary:
        server = await self.repository.mcp_server_by_id(server_id)
        if server is None:
            raise McpNotFoundError("MCP server")
        return server


def _mock_repos() -> tuple[_MockRepo, ...]:
    return (
        _MockRepo(
            full_name="pivot/ai-agent-foundation",
            private=True,
            default_branch="main",
            description="Pivot AI agent foundation POC repository.",
            files=(
                _MockFile("README.md", "# Pivot\n\nAI Agent Foundation POC repository."),
                _MockFile(
                    "docs/architecture.md",
                    "GitHub connector read operations are isolated from identity login.",
                ),
                _MockFile(
                    "src/lib.rs",
                    (
                        "pub struct AgentRuntime {}\n\n"
                        "pub fn route_intent(input: &str) -> &'static str {\n"
                        '    if input.contains("repo") { "code_search" } else { "chat" }\n'
                        "}"
                    ),
                ),
            ),
            issues=(
                _MockIssue(
                    42,
                    "Track GitHub connector read smoke",
                    "open",
                    "Repo search and file read should be exposed through Tool Registry.",
                ),
            ),
            pull_requests=(
                _MockPullRequest(
                    7,
                    "Add connector audit surface",
                    "open",
                    "Adds read-only GitHub connector audit records.",
                    "main",
                    "feature/github-connector",
                ),
            ),
        ),
        _MockRepo(
            full_name="pivot/training-demo",
            private=False,
            default_branch="main",
            description="Demo training app content and examples.",
            files=(
                _MockFile(
                    "training/security.md",
                    "Always rotate credentials and review access scopes.",
                ),
            ),
            issues=(
                _MockIssue(
                    3,
                    "Refresh security training sample",
                    "closed",
                    "Update sample material for credential rotation.",
                ),
            ),
            pull_requests=(
                _MockPullRequest(
                    2,
                    "Update training security doc",
                    "merged",
                    "Updates the credential rotation section.",
                    "main",
                    "docs/security-training",
                ),
            ),
        ),
    )


def _repo_summary(repo: _MockRepo) -> GitHubRepoSummary:
    return GitHubRepoSummary(
        full_name=repo.full_name,
        private=repo.private,
        default_branch=repo.default_branch,
        description=repo.description,
    )


def _find_repo(full_name: str) -> _MockRepo:
    repo_name = _required_text(full_name, "repo")
    for repo in _mock_repos():
        if repo.full_name == repo_name:
            return repo
    raise ConnectorNotFoundError("GitHub repo")


def _normalize_github_scopes(scopes: list[str] | None) -> list[str]:
    normalized = scopes or GITHUB_READ_SCOPES
    if not normalized:
        raise ConnectorInvalidRequestError("scopes must not be empty")
    if any(scope in {"repo", "write:repo"} for scope in normalized):
        raise ConnectorInvalidRequestError("write repo scopes are not supported in M3.6")
    return normalized


def _normalize_feishu_scopes(scopes: list[str] | None) -> list[str]:
    normalized = scopes or FEISHU_SCOPES
    if not normalized:
        raise ConnectorInvalidRequestError("scopes must not be empty")
    if "im:message:send" not in normalized:
        raise ConnectorInvalidRequestError("im:message:send scope is required")
    return normalized


def _required_text(value: str, field: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise ConnectorInvalidRequestError(f"{field} is required")
    return trimmed


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


def _language_for_path(path: str) -> str:
    suffix = path.rsplit(".", 1)[-1] if "." in path else ""
    return {

        "ts": "typescript",
        "tsx": "typescript",
        "py": "python",
        "md": "markdown",
        "sql": "sql",
    }.get(suffix, "text")


def _risk_result(
    risk_level: str,
    approval_policy: dict[str, object],
    approved_by: str | None,
) -> dict[str, object]:
    return {
        "risk_level": risk_level,
        "approval_policy": approval_policy,
        "approval_required": _requires_approval(risk_level, approval_policy),
        "approved": approved_by is not None,
        "approved_by": approved_by,
    }


def _requires_approval(risk_level: str, approval_policy: dict[str, object]) -> bool:
    return risk_level == "high" and approval_policy.get("mode", "manual") != "auto"


def _symbol_from_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if stripped.startswith("pub struct ") or stripped.startswith("struct "):
        name = stripped.replace("pub struct ", "", 1).replace("struct ", "", 1)
        return ("struct", name.split("{", 1)[0].strip())
    if stripped.startswith("pub fn ") or stripped.startswith("fn "):
        name = stripped.replace("pub fn ", "", 1).replace("fn ", "", 1)
        return ("function", name.split("(", 1)[0].strip())
    return None


def _contains_write_command(command: str) -> bool:
    write_markers = (
        " rm ",
        " rm -",
        "git push",
        "git commit",
        "sed -i",
        ">",
        ">>",
        "npm publish",
        "cargo publish",
        "python -c",
    )
    normalized = f" {command} "
    return any(marker in normalized for marker in write_markers)


def _required_mcp_text(value: str, field: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise McpInvalidRequestError(f"{field} is required")
    return trimmed


def _required_media_text(value: str, field: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise MediaInvalidRequestError(f"{field} is required")
    return trimmed


def _normalize_code(value: str) -> str:
    normalized = "".join(
        character.lower() if character.isascii() and character.isalnum() else "_"
        for character in value.strip()
    ).strip("_")
    return normalized or "server"


def _mock_discovered_mcp_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": "registry.search",
            "schema": {
                "input_schema": {
                    "type": "object",
                    "required": ["query"],
                    "properties": {"query": {"type": "string"}},
                },
                "output_schema": {
                    "type": "object",
                    "required": ["items"],
                    "properties": {
                        "items": {"type": "array"},
                        "server": {"type": "string"},
                        "tool": {"type": "string"},
                    },
                },
            },
        },
        {
            "name": "training.lookup",
            "schema": {
                "input_schema": {
                    "type": "object",
                    "required": ["topic"],
                    "properties": {"topic": {"type": "string"}},
                },
                "output_schema": {
                    "type": "object",
                    "required": ["items"],
                    "properties": {
                        "items": {"type": "array"},
                        "server": {"type": "string"},
                        "tool": {"type": "string"},
                    },
                },
            },
        },
    ]


def _mcp_proxy_output(
    context: McpToolCallContext,
    input_value: dict[str, object],
    user_id: str,
) -> dict[str, object]:
    return {
        "items": [
            {
                "title": f"Mock MCP result from {context.mcp_tool_name}",
                "input": input_value,
                "actor_user_id": user_id,
            }
        ],
        "server": context.server_name,
        "tool": context.mcp_tool_name,
    }


def _validate_mcp_output_shape(schema: dict[str, object], output: dict[str, object]) -> None:
    required = schema.get("required")
    if not isinstance(required, list):
        return
    for key in required:
        if isinstance(key, str) and key not in output:
            raise McpInvalidRequestError(f"MCP output missing required field: {key}")


def _normalize_size(value: str | None) -> str:
    size = _optional_text(value) or "1024x1024"
    _parse_size(size)
    return size


def _parse_size(value: str) -> tuple[int, int]:
    parts = value.split("x", 1)
    if len(parts) != 2:
        raise MediaInvalidRequestError("size must use WIDTHxHEIGHT syntax")
    try:
        width = int(parts[0])
        height = int(parts[1])
    except ValueError as error:
        raise MediaInvalidRequestError("size dimensions must be integers") from error
    if width < 256 or width > 2048 or height < 256 or height > 2048:
        raise MediaInvalidRequestError("size dimensions must be between 256 and 2048")
    return width, height


def _render_mock_svg(prompt: str, style: str, width: int, height: int, model_name: str) -> str:
    escaped_prompt = escape(prompt[:120])
    escaped_style = escape(style[:120])
    escaped_model = escape(model_name[:120])
    title_size = max(18, min(width // 24, 42))
    body_size = max(12, min(width // 40, 24))
    pad = min(width, height) // 16
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">'
        '<rect width="100%" height="100%" fill="#f7fafc"/>'
        f'<rect x="{pad}" y="{pad}" width="{width - (pad * 2)}" height="{height - (pad * 2)}" '
        'rx="24" fill="#ffffff" stroke="#d9dee7" stroke-width="2"/>'
        f'<circle cx="{width // 5}" cy="{height // 4}" r="{min(width, height) // 9}" '
        'fill="#e7f0f8"/>'
        f'<rect x="{width // 4}" y="{height * 2 // 3}" width="{width // 2}" '
        f'height="{height // 14}" rx="14" fill="#1f7a4c" opacity="0.14"/>'
        f'<text x="50%" y="43%" text-anchor="middle" font-family="Inter, Arial, sans-serif" '
        f'font-size="{title_size}" font-weight="700" fill="#151922">{escaped_prompt}</text>'
        f'<text x="50%" y="52%" text-anchor="middle" font-family="Inter, Arial, sans-serif" '
        f'font-size="{body_size}" fill="#647084">Style: {escaped_style}</text>'
        f'<text x="50%" y="59%" text-anchor="middle" font-family="Inter, Arial, sans-serif" '
        f'font-size="{body_size}" fill="#647084">Model: {escaped_model}</text>'
        "</svg>"
    )


def _media_preview_url(asset_id: str) -> str:
    return f"/api/admin/media/assets/{asset_id}/preview"
