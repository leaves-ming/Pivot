from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class GitHubConnectorSummary(BaseModel):
    id: str
    code: str
    provider: str
    auth_type: str
    config_schema: dict[str, Any]
    enabled: bool
    credential_count: int
    created_at: str
    updated_at: str


class FeishuConnectorSummary(GitHubConnectorSummary):
    group_count: int


class ConnectorCredentialSummary(BaseModel):
    id: str
    connector_id: str
    scope_type: str
    scope_id: Optional[str]
    auth_type: str
    scopes: list[str]
    secret_ref: str
    masked_value: str
    created_at: str


class BindGitHubCredentialRequest(BaseModel):
    token: Optional[str] = None
    scopes: Optional[list[str]] = None
    auth_type: Optional[str] = None


class BindFeishuCredentialRequest(BaseModel):
    app_id: Optional[str] = None
    app_secret: Optional[str] = None
    scopes: Optional[list[str]] = None


class RepoSearchRequest(BaseModel):
    query: str


class ListRepoFilesRequest(BaseModel):
    repo: str
    reference: Optional[str] = None


class ReadFileRequest(BaseModel):
    repo: str
    path: str
    reference: Optional[str] = None


class LexicalSearchRequest(BaseModel):
    repo: str
    query: str
    path_prefix: Optional[str] = None
    limit: Optional[int] = None


class ReadFileRangeRequest(BaseModel):
    repo: str
    path: str
    start_line: int
    end_line: int
    reference: Optional[str] = None


class SymbolIndexRequest(BaseModel):
    repo: str


class CommandSandboxRequest(BaseModel):
    command: list[str]
    approved: Optional[bool] = None


class CodeQuestionRequest(BaseModel):
    repo: str
    question: str
    paths: Optional[list[str]] = None


class ReadNumberedResourceRequest(BaseModel):
    repo: str
    number: int


class GitHubRepoSummary(BaseModel):
    full_name: str
    private: bool
    default_branch: str
    description: str


class GitHubRepoFileSummary(BaseModel):
    repo: str
    path: str
    reference: str
    size_bytes: int
    language: str


class LexicalSearchHit(BaseModel):
    repo: str
    path: str
    line_number: int
    line: str
    score: float


class GitHubFileContent(BaseModel):
    repo: str
    path: str
    reference: str
    content: str


class GitHubFileRange(BaseModel):
    repo: str
    path: str
    reference: str
    start_line: int
    end_line: int
    content: str


class SymbolIndexEntry(BaseModel):
    repo: str
    path: str
    symbol: str
    kind: str
    line_number: int


class CommandSandboxDecision(BaseModel):
    allowed: bool
    requires_approval: bool
    reason: str
    policy: dict[str, Any]


class CodeQuestionPrompt(BaseModel):
    repo: str
    question: str
    prompt: str
    context_files: list[str]
    safety: dict[str, Any]


class GitHubIssueSummary(BaseModel):
    repo: str
    number: int
    title: str
    state: str
    body: str


class GitHubPullRequestSummary(GitHubIssueSummary):
    base: str
    head: str


class UpsertFeishuGroupConfigRequest(BaseModel):
    name: str
    chat_id: str
    message_template: Optional[str] = None
    enabled: Optional[bool] = None
    metadata: Optional[dict[str, Any]] = None


class FeishuGroupConfig(BaseModel):
    id: str
    connector_id: str
    name: str
    chat_id: str
    message_template: str
    enabled: bool
    metadata: dict[str, Any]
    created_at: str
    updated_at: str


class SendFeishuMessageRequest(BaseModel):
    message: str
    title: Optional[str] = None
    chat_id: Optional[str] = None
    task_id: Optional[str] = None
    user_id: Optional[str] = None
    approved_by: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


class SendFeishuMessageResponse(BaseModel):
    delivery_id: str
    status: str
    chat_id: str
    message: str
    tool_call_id: str
    notification_id: Optional[str]
    approval_required: bool


class FeishuTool(BaseModel):
    id: str
    risk_level: str
    approval_policy: dict[str, Any]


class McpServerSummary(BaseModel):
    id: str
    tenant_id: str
    name: str
    endpoint: str
    secret_ref: Optional[str]
    masked_secret: Optional[str]
    enabled: bool
    tool_count: int
    created_at: str
    updated_at: str


class McpToolSummary(BaseModel):
    id: str
    mcp_server_id: str
    server_name: str
    name: str
    schema: dict[str, Any]
    tool_registry_id: Optional[str]
    tool_code: Optional[str]
    discovered_at: str


class CreateMcpServerRequest(BaseModel):
    name: str
    endpoint: str
    secret: Optional[str] = None
    enabled: Optional[bool] = None


class EnableMcpServerRequest(BaseModel):
    enabled: bool


class CallMcpToolRequest(BaseModel):
    input: dict[str, Any]
    approved_by: Optional[str] = None


class McpToolCallResult(BaseModel):
    status: str
    output: dict[str, Any]
    tool_call_id: str


class CallMcpToolResponse(BaseModel):
    result: McpToolCallResult
    output: dict[str, Any]


class McpToolCallContext(BaseModel):
    mcp_tool_id: str
    mcp_tool_name: str
    server_name: str
    tool_id: str
    permission_code: str
    risk_level: str
    approval_policy: dict[str, Any]
    output_schema: dict[str, Any]


class MediaAssetSummary(BaseModel):
    id: str
    media_job_id: Optional[str]
    storage_uri: str
    mime_type: Optional[str]
    preview_url: str
    metadata: dict[str, Any]
    created_at: str


class MediaJobSummary(BaseModel):
    id: str
    status: str
    tool_call_id: Optional[str]
    tool_code: Optional[str]
    model_profile_id: Optional[str]
    model_name: Optional[str]
    prompt: Optional[str]
    asset_id: Optional[str]
    cost: Optional[str]
    latency_ms: Optional[int]
    policy_result: dict[str, Any]
    metadata: dict[str, Any]
    created_at: str
    updated_at: str
    asset: Optional[MediaAssetSummary]


class CreateMediaGenerationRequest(BaseModel):
    prompt: str
    size: Optional[str] = None
    style: Optional[str] = None
    negative_prompt: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


class CreateMediaGenerationResponse(BaseModel):
    job: MediaJobSummary


class MediaAssetPreview(BaseModel):
    mime_type: str
    content: str


class MediaTool(BaseModel):
    id: str
    code: str
    name: str
    permission_code: str
    risk_level: str
    approval_policy: dict[str, Any]
    enabled: bool


class MediaModelRoute(BaseModel):
    provider_type: str
    deployment_id: str
    endpoint: str
    model_profile_id: str
    model_name: str
