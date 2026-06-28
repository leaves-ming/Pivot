from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any, Mapping, Optional, cast

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.app import create_app
from pivot.api.deps import request_transaction
from pivot.settings import Settings


class FakeResult:
    def __init__(
        self,
        rows: Optional[list[Mapping[str, Any]]] = None,
        scalar: Optional[object] = None,
    ) -> None:
        self.rows = rows or []
        self.scalar = scalar

    def mappings(self) -> FakeResult:
        return self

    def all(self) -> list[Mapping[str, Any]]:
        return self.rows

    def first(self) -> Optional[Mapping[str, Any]]:
        return self.rows[0] if self.rows else None

    def scalar_one_or_none(self) -> Optional[object]:
        return self.scalar


class FakeSession:
    def __init__(self, results: list[FakeResult]) -> None:
        self.results = results
        self.statements: list[str] = []
        self.params: list[Optional[Mapping[str, Any]]] = []

    async def execute(
        self,
        statement: object,
        params: Optional[Mapping[str, Any]] = None,
    ) -> FakeResult:
        self.statements.append(str(statement))
        self.params.append(params)
        return self.results.pop(0)


def test_github_connector_routes_match_admin_page_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_github_connector_row(credential_count=0)]),
            FakeResult([_github_connector_row(credential_count=1)]),
            FakeResult([_github_credential_row()]),
            FakeResult([_github_connector_row(credential_count=0)]),
            FakeResult(scalar=1),
            FakeResult(scalar="secret-1"),
            FakeResult(scalar="credential-1"),
            FakeResult([_github_credential_row()]),
            FakeResult(),
            FakeResult([_github_connector_row(credential_count=1)]),
            FakeResult([_github_credential_row()]),
            FakeResult(),
            FakeResult([_github_connector_row(credential_count=1)]),
            FakeResult([_github_credential_row()]),
            FakeResult(),
            FakeResult([_github_connector_row(credential_count=1)]),
            FakeResult([_github_credential_row()]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        summary = test_client.get("/api/admin/connectors/github")
        credential = test_client.get("/api/admin/connectors/github/credential")
        bound = test_client.post(
            "/api/admin/connectors/github/credential",
            json={"token": "ghp_demo_token", "scopes": ["repo:read"], "auth_type": "user_token"},
        )
        repos = test_client.get("/api/admin/connectors/github/repos")
        search = test_client.post(
            "/api/admin/connectors/github/repos/search",
            json={"query": "training"},
        )
        file = test_client.post(
            "/api/admin/connectors/github/read-file",
            json={"repo": "pivot/ai-agent-foundation", "path": "README.md", "reference": "main"},
        )

    assert summary.status_code == 200
    assert summary.json()["data"]["code"] == "github_connector"
    assert credential.status_code == 200
    assert credential.json()["data"]["masked_value"] == "gh********oken"
    assert bound.status_code == 200
    assert bound.json()["data"]["scopes"] == ["repo:read"]
    assert repos.status_code == 200
    assert repos.json()["data"][0]["full_name"] == "pivot/ai-agent-foundation"
    assert search.status_code == 200
    assert search.json()["data"][0]["full_name"] == "pivot/training-demo"
    assert file.status_code == 200
    assert file.json()["data"]["content"].startswith("# Pivot")
    assert "FROM ai_connector connector" in session.statements[0]
    assert "INSERT INTO sys_secret" in session.statements[5]
    assert "INSERT INTO ai_connector_credential" in session.statements[6]
    assert "INSERT INTO sys_audit_log" in session.statements[8]
    assert "connector_credential" not in bound.text
    assert session.params[0] == {
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "connector_code": "github_connector",
    }
    assert session.params[5] is not None
    assert session.params[5]["masked_value"] == "gh********oken"
    assert session.params[6] is not None
    assert session.params[6]["scope_type"] == "user"
    assert session.params[8] is not None
    assert session.params[8]["action"] == "ai.connector.github.credential_bind"


def test_github_repo_requires_bound_credential() -> None:
    session = FakeSession(
        [
            FakeResult([_github_connector_row(credential_count=0)]),
            FakeResult([]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.get("/api/admin/connectors/github/repos")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "connector_credential_not_bound"
    assert "INSERT INTO sys_audit_log" not in "\n".join(session.statements)


def test_github_code_helper_routes_match_api_shape() -> None:
    session = FakeSession(
        [
            FakeResult([_github_connector_row(credential_count=1)]),
            FakeResult([_github_credential_row()]),
            FakeResult(),
            FakeResult([_github_connector_row(credential_count=1)]),
            FakeResult([_github_credential_row()]),
            FakeResult(),
            FakeResult([_github_connector_row(credential_count=1)]),
            FakeResult([_github_credential_row()]),
            FakeResult(),
            FakeResult([_github_connector_row(credential_count=1)]),
            FakeResult([_github_credential_row()]),
            FakeResult(),
            FakeResult([_github_connector_row(credential_count=1)]),
            FakeResult([_github_credential_row()]),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        lexical = test_client.post(
            "/api/admin/connectors/github/repos/lexical-search",
            json={"repo": "pivot/ai-agent-foundation", "query": "connector", "limit": 5},
        )
        file_range = test_client.post(
            "/api/admin/connectors/github/read-range",
            json={
                "repo": "pivot/ai-agent-foundation",
                "path": "src/lib.rs",
                "start_line": 1,
                "end_line": 3,
            },
        )
        symbols = test_client.post(
            "/api/admin/connectors/github/symbol-index",
            json={"repo": "pivot/ai-agent-foundation"},
        )
        sandbox = test_client.post(
            "/api/admin/connectors/github/command-sandbox",
            json={"command": ["rg", "AgentRuntime"], "approved": True},
        )
        prompt = test_client.post(
            "/api/admin/connectors/github/code-question-prompt",
            json={
                "repo": "pivot/ai-agent-foundation",
                "question": "Where is intent routing?",
                "paths": ["src/lib.rs"],
            },
        )

    assert lexical.status_code == 200
    assert lexical.json()["data"][0]["path"] == "docs/architecture.md"
    assert file_range.status_code == 200
    assert file_range.json()["data"]["start_line"] == 1
    assert "AgentRuntime" in file_range.json()["data"]["content"]
    assert symbols.status_code == 200
    assert symbols.json()["data"][0]["symbol"] == "AgentRuntime"
    assert sandbox.status_code == 200
    assert sandbox.json()["data"]["allowed"] is True
    assert sandbox.json()["data"]["requires_approval"] is False
    assert prompt.status_code == 200
    assert prompt.json()["data"]["context_files"] == ["src/lib.rs"]
    assert "Do not edit files" in prompt.json()["data"]["prompt"]


def test_feishu_connector_group_and_send_message_routes() -> None:
    session = FakeSession(
        [
            FakeResult([_feishu_connector_row(credential_count=1, group_count=1)]),
            FakeResult([_feishu_connector_row(credential_count=1, group_count=1)]),
            FakeResult([_feishu_credential_row()]),
            FakeResult([_feishu_connector_row(credential_count=0, group_count=1)]),
            FakeResult(scalar=1),
            FakeResult(scalar="secret-2"),
            FakeResult(scalar="credential-2"),
            FakeResult([_feishu_credential_row()]),
            FakeResult(),
            FakeResult([_feishu_connector_row(credential_count=1, group_count=1)]),
            FakeResult([_feishu_group_row()]),
            FakeResult([_feishu_connector_row(credential_count=1, group_count=1)]),
            FakeResult(scalar="group-1"),
            FakeResult([_feishu_group_row(name="Updated Group")]),
            FakeResult(),
            FakeResult([_feishu_connector_row(credential_count=1, group_count=1)]),
            FakeResult([_feishu_credential_row()]),
            FakeResult([_feishu_tool_row()]),
            FakeResult(scalar="notification-1"),
            FakeResult(scalar="tool-call-1"),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        summary = test_client.get("/api/admin/connectors/feishu")
        credential = test_client.get("/api/admin/connectors/feishu/credential")
        bound = test_client.post(
            "/api/admin/connectors/feishu/credential",
            json={"app_id": "cli_demo", "app_secret": "secret", "scopes": ["im:message:send"]},
        )
        groups = test_client.get("/api/admin/connectors/feishu/groups")
        group = test_client.post(
            "/api/admin/connectors/feishu/groups",
            json={
                "name": "Updated Group",
                "chat_id": "oc_demo",
                "message_template": "Hello {{message}}",
                "enabled": True,
                "metadata": {"purpose": "training_notification"},
            },
        )
        sent = test_client.post(
            "/api/admin/connectors/feishu/send-message",
            json={
                "chat_id": "oc_demo",
                "title": "Training",
                "message": "Required",
                "task_id": "00000000-0000-0000-0000-000000014101",
                "user_id": "00000000-0000-0000-0000-000000009002",
                "metadata": {"surface": "admin_connectors"},
            },
        )

    assert summary.status_code == 200
    assert summary.json()["data"]["group_count"] == 1
    assert credential.status_code == 200
    assert credential.json()["data"]["auth_type"] == "app_credential"
    assert bound.status_code == 200
    assert bound.json()["data"]["masked_value"] == "no********cret"
    assert groups.status_code == 200
    assert groups.json()["data"][0]["chat_id"] == "oc_demo"
    assert group.status_code == 200
    assert group.json()["data"]["name"] == "Updated Group"
    assert sent.status_code == 200
    assert sent.json()["data"]["status"] == "mock_delivered"
    assert sent.json()["data"]["notification_id"] == "notification-1"
    assert "INSERT INTO ai_feishu_group_config" in session.statements[12]
    assert "INSERT INTO training_notification_status" in session.statements[18]
    assert "INSERT INTO ai_tool_call" in session.statements[19]
    assert session.params[19] is not None
    assert session.params[19]["status"] == "succeeded"
    assert session.params[20] is not None
    assert session.params[20]["action"] == "ai.connector.feishu.message_send"


def test_feishu_credential_rejects_missing_message_scope() -> None:
    session = FakeSession([FakeResult([_feishu_connector_row(credential_count=0, group_count=0)])])
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/admin/connectors/feishu/credential",
            json={"app_id": "cli_demo", "app_secret": "secret", "scopes": ["contact:read"]},
        )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_connector_request"
    assert "INSERT INTO sys_secret" not in "\n".join(session.statements)


def test_mcp_routes_discover_and_call_tools() -> None:
    session = FakeSession(
        [
            FakeResult([_mcp_server_row()]),
            FakeResult(scalar=1),
            FakeResult(scalar="secret-mcp"),
            FakeResult(scalar="mcp-server-2"),
            FakeResult([_mcp_server_row(id="mcp-server-2", name="Local MCP")]),
            FakeResult(),
            FakeResult([_mcp_tool_row()]),
            FakeResult(scalar="mcp-server-1"),
            FakeResult([_mcp_server_row(enabled=False)]),
            FakeResult(),
            FakeResult([_mcp_server_row()]),
            FakeResult(scalar="mcp-tool-1"),
            FakeResult(),
            FakeResult(scalar="mcp-tool-2"),
            FakeResult(),
            FakeResult([_mcp_tool_row(), _mcp_tool_row(id="mcp-tool-2", name="training.lookup")]),
            FakeResult(),
            FakeResult(scalar="ai:tool:mcp_registry_search"),
            FakeResult(scalar=True),
            FakeResult([_mcp_tool_call_context_row()]),
            FakeResult(scalar="tool-call-mcp-1"),
            FakeResult(),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        servers = test_client.get("/api/admin/mcp/servers")
        created = test_client.post(
            "/api/admin/mcp/servers",
            json={
                "name": "Local MCP",
                "endpoint": "http://127.0.0.1:7090/mcp",
                "secret": "mcp-secret",
            },
        )
        tools = test_client.get("/api/admin/mcp/tools")
        enabled = test_client.post(
            "/api/admin/mcp/servers/mcp-server-1/enable",
            json={"enabled": False},
        )
        discovered = test_client.post("/api/admin/mcp/servers/mcp-server-1/discover")
        called = test_client.post(
            "/api/admin/mcp/tools/mcp-tool-1/call",
            json={"input": {"query": "agent"}, "approved_by": None},
        )

    assert servers.status_code == 200
    assert servers.json()["data"][0]["tool_count"] == 1
    assert created.status_code == 200
    assert created.json()["data"]["masked_secret"] == "mc********cret"
    assert tools.status_code == 200
    assert tools.json()["data"][0]["tool_code"] == "mcp_registry_search"
    assert enabled.status_code == 200
    assert enabled.json()["data"]["enabled"] is False
    assert discovered.status_code == 200
    assert [tool["name"] for tool in discovered.json()["data"]] == [
        "registry.search",
        "training.lookup",
    ]
    assert called.status_code == 200
    assert called.json()["data"]["result"]["status"] == "succeeded"
    assert called.json()["data"]["output"]["server"] == "Demo MCP"
    assert "INSERT INTO ai_mcp_server" in session.statements[3]
    assert "INSERT INTO ai_mcp_tool" in session.statements[11]
    assert "INSERT INTO ai_tool_call" in session.statements[20]


def test_media_routes_generate_and_preview_assets() -> None:
    session = FakeSession(
        [
            FakeResult([_media_job_row()]),
            FakeResult(scalar=True),
            FakeResult([_media_tool_row()]),
            FakeResult([_media_model_route_row()]),
            FakeResult(scalar="media-tool-call-1"),
            FakeResult(scalar="media-job-1"),
            FakeResult(scalar="scheduler-job-1"),
            FakeResult(),
            FakeResult(scalar="media-asset-1"),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult(),
            FakeResult([_media_job_row(status="succeeded", asset_id="media-asset-1")]),
            FakeResult(),
            FakeResult([{"mime_type": "image/svg+xml", "metadata": {"preview_svg": "<svg />"}}]),
        ]
    )
    app = _app_with_session(session)

    with TestClient(app) as test_client:
        jobs = test_client.get("/api/admin/media/jobs")
        generated = test_client.post(
            "/api/admin/media/generate-image",
            json={
                "prompt": "Training reminder banner",
                "size": "512x512",
                "style": "quiet enterprise illustration",
                "metadata": {"source": "admin_media_page"},
            },
        )
        preview = test_client.get("/api/admin/media/assets/media-asset-1/preview")

    assert jobs.status_code == 200
    assert jobs.json()["data"][0]["asset"]["preview_url"].endswith("/preview")
    assert generated.status_code == 200
    assert generated.json()["data"]["job"]["status"] == "succeeded"
    assert generated.json()["data"]["job"]["asset_id"] == "media-asset-1"
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("image/svg+xml")
    assert preview.text == "<svg />"
    assert "INSERT INTO ai_media_job" in session.statements[5]
    assert "INSERT INTO ai_media_asset" in session.statements[8]
    assert session.params[15] == {
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "asset_id": "media-asset-1",
    }


def _app_with_session(session: FakeSession):
    app = create_app(Settings(env="test", database_url=None))

    async def fake_request_transaction() -> AsyncGenerator[AsyncSession, None]:
        yield cast(AsyncSession, session)

    app.dependency_overrides[request_transaction] = fake_request_transaction
    return app


def _github_connector_row(*, credential_count: int) -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000019001",
        "code": "github_connector",
        "provider": "github",
        "auth_type": "user_token_or_github_app",
        "config_schema": {"type": "object"},
        "enabled": True,
        "credential_count": credential_count,
        "created_at": "2026-06-28T00:00:00+00:00",
        "updated_at": "2026-06-28T00:00:00+00:00",
    }


def _feishu_connector_row(*, credential_count: int, group_count: int) -> dict[str, Any]:
    return {
        **_github_connector_row(credential_count=credential_count),
        "id": "00000000-0000-0000-0000-000000020001",
        "code": "feishu_connector",
        "provider": "feishu",
        "auth_type": "app_credential",
        "group_count": group_count,
    }


def _github_credential_row() -> dict[str, Any]:
    return {
        "id": "credential-1",
        "connector_id": "00000000-0000-0000-0000-000000019001",
        "scope_type": "user",
        "scope_id": "00000000-0000-0000-0000-000000009001",
        "auth_type": "user_token",
        "scopes": ["repo:read"],
        "secret_ref": "secret-1",
        "masked_value": "gh********oken",
        "created_at": "2026-06-28T00:00:00+00:00",
    }


def _feishu_credential_row() -> dict[str, Any]:
    return {
        **_github_credential_row(),
        "id": "credential-2",
        "connector_id": "00000000-0000-0000-0000-000000020001",
        "scope_type": "tenant",
        "scope_id": "00000000-0000-0000-0000-000000000101",
        "auth_type": "app_credential",
        "scopes": ["im:message:send"],
        "secret_ref": "secret-2",
        "masked_value": "no********cret",
    }


def _feishu_group_row(*, name: str = "Training Required Group") -> dict[str, Any]:
    return {
        "id": "group-1",
        "connector_id": "00000000-0000-0000-0000-000000020001",
        "name": name,
        "chat_id": "oc_demo",
        "message_template": "Hello {{message}}",
        "enabled": True,
        "metadata": {"purpose": "training_notification"},
        "created_at": "2026-06-28T00:00:00+00:00",
        "updated_at": "2026-06-28T00:00:00+00:00",
    }


def _feishu_tool_row() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000016001",
        "risk_level": "medium",
        "approval_policy": {"mode": "auto"},
    }


def _mcp_server_row(
    *,
    id: str = "mcp-server-1",
    name: str = "Demo MCP",
    enabled: bool = True,
) -> dict[str, Any]:
    return {
        "id": id,
        "tenant_id": "00000000-0000-0000-0000-000000000101",
        "name": name,
        "endpoint": "http://127.0.0.1:7090/mcp",
        "secret_ref": "secret-mcp",
        "masked_secret": "mc********cret",
        "enabled": enabled,
        "tool_count": 1,
        "created_at": "2026-06-28T00:00:00+00:00",
        "updated_at": "2026-06-28T00:00:00+00:00",
    }


def _mcp_tool_row(
    *,
    id: str = "mcp-tool-1",
    name: str = "registry.search",
) -> dict[str, Any]:
    return {
        "id": id,
        "mcp_server_id": "mcp-server-1",
        "server_name": "Demo MCP",
        "name": name,
        "schema": {
            "input_schema": {"type": "object"},
            "output_schema": {"type": "object", "required": ["items"]},
        },
        "tool_registry_id": "tool-registry-1",
        "tool_code": "mcp_registry_search",
        "discovered_at": "2026-06-28T00:00:00+00:00",
    }


def _mcp_tool_call_context_row() -> dict[str, Any]:
    return {
        "mcp_tool_id": "mcp-tool-1",
        "mcp_tool_name": "registry.search",
        "server_name": "Demo MCP",
        "tool_id": "tool-registry-1",
        "permission_code": "ai:tool:mcp_registry_search",
        "risk_level": "medium",
        "approval_policy": {"mode": "auto"},
        "output_schema": {"type": "object", "required": ["items"]},
    }


def _media_job_row(
    *,
    status: str = "succeeded",
    asset_id: str = "media-asset-1",
) -> dict[str, Any]:
    return {
        "id": "media-job-1",
        "status": status,
        "tool_call_id": "media-tool-call-1",
        "tool_code": "media_generate_image",
        "model_profile_id": "model-profile-1",
        "model_name": "demo-image-model",
        "prompt": "Training reminder banner",
        "asset_id": asset_id,
        "cost": "0",
        "latency_ms": 12,
        "policy_result": {"status": "allowed"},
        "metadata": {"source": "admin_media_page"},
        "created_at": "2026-06-28T00:00:00+00:00",
        "updated_at": "2026-06-28T00:00:00+00:00",
        "media_asset_id": asset_id,
        "media_asset_job_id": "media-job-1",
        "storage_uri": "pivot://media/media-job-1/preview.svg",
        "mime_type": "image/svg+xml",
        "asset_metadata": {"preview_svg": "<svg />"},
        "asset_created_at": "2026-06-28T00:00:00+00:00",
    }


def _media_tool_row() -> dict[str, Any]:
    return {
        "id": "media-tool-1",
        "code": "media_generate_image",
        "name": "Generate image",
        "permission_code": "ai:tool:media_generate",
        "risk_level": "medium",
        "approval_policy": {"mode": "auto"},
        "enabled": True,
    }


def _media_model_route_row() -> dict[str, Any]:
    return {
        "provider_type": "mock",
        "deployment_id": "deployment-1",
        "endpoint": "mock://media",
        "model_profile_id": "model-profile-1",
        "model_name": "demo-image-model",
    }
