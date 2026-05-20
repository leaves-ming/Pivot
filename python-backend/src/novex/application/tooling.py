from __future__ import annotations

import time
from typing import Any

from pivot.domain.tooling import (
    CreateToolRequest,
    ExecuteToolRequest,
    ExecuteToolResponse,
    ToolCallSummary,
    ToolSummary,
    UpdateToolRequest,
)
from pivot.infrastructure.repositories.tooling import ToolingRepository

TOOL_TYPES = {"http", "function", "mcp", "connector", "sandbox", "model", "media"}
RISK_LEVELS = {"low", "medium", "high"}


class ToolingNotFoundError(Exception):
    def __init__(self, resource: str) -> None:
        super().__init__(resource)
        self.resource = resource


class ToolingInvalidRequestError(Exception):
    pass


class ToolingApplicationService:
    def __init__(self, repository: ToolingRepository) -> None:
        self.repository = repository

    async def list_tools(self) -> list[ToolSummary]:
        return await self.repository.list_tools()

    async def tool_by_id(self, tool_id: str) -> ToolSummary:
        tool = await self.repository.tool_by_id(tool_id)
        if tool is None:
            raise ToolingNotFoundError("tool")
        return tool

    async def create_tool(self, request: CreateToolRequest) -> ToolSummary:
        code = _normalize_code(request.code)
        name = _required_text(request.name, "name")
        tool_type = _normalize_tool_type(request.tool_type)
        risk_level = _normalize_risk_level(request.risk_level)
        _validate_schema(request.input_schema, "input_schema")
        _validate_schema(request.output_schema, "output_schema")
        permission_code = _normalize_permission_code(request.permission_code)
        approval_policy = _json_object(request.approval_policy, "approval_policy")
        metadata = _json_object(request.metadata, "metadata")
        timeout_seconds = _clamp(request.timeout_seconds or 30, 1, 300)
        enabled = True if request.enabled is None else request.enabled

        return await self.repository.create_tool(
            code=code,
            name=name,
            description=request.description,
            tool_type=tool_type,
            input_schema=request.input_schema,
            output_schema=request.output_schema,
            permission_code=permission_code,
            risk_level=risk_level,
            approval_policy=approval_policy,
            timeout_seconds=timeout_seconds,
            metadata=metadata,
            enabled=enabled,
        )

    async def update_tool(self, tool_id: str, request: UpdateToolRequest) -> ToolSummary:
        name = _required_text(request.name, "name") if request.name is not None else None
        tool_type = (
            _normalize_tool_type(request.tool_type) if request.tool_type is not None else None
        )
        if request.input_schema is not None:
            _validate_schema(request.input_schema, "input_schema")
        if request.output_schema is not None:
            _validate_schema(request.output_schema, "output_schema")
        permission_code = (
            _normalize_permission_code(request.permission_code)
            if request.permission_code is not None
            else None
        )
        risk_level = (
            _normalize_risk_level(request.risk_level) if request.risk_level is not None else None
        )
        approval_policy = (
            _json_object(request.approval_policy, "approval_policy")
            if request.approval_policy is not None
            else None
        )
        metadata = (
            _json_object(request.metadata, "metadata") if request.metadata is not None else None
        )
        timeout_seconds = (
            _clamp(request.timeout_seconds, 1, 300) if request.timeout_seconds is not None else None
        )
        updated = await self.repository.update_tool(
            tool_id=tool_id,
            name=name,
            description=request.description,
            tool_type=tool_type,
            input_schema=request.input_schema,
            output_schema=request.output_schema,
            permission_code=permission_code,
            risk_level=risk_level,
            approval_policy=approval_policy,
            timeout_seconds=timeout_seconds,
            metadata=metadata,
            enabled=request.enabled,
        )
        if updated is None:
            raise ToolingNotFoundError("tool")
        return await self.tool_by_id(tool_id)

    async def enable_tool(self, tool_id: str, enabled: bool) -> ToolSummary:
        updated = await self.repository.enable_tool(tool_id, enabled)
        if updated is None:
            raise ToolingNotFoundError("tool")
        return await self.tool_by_id(tool_id)

    async def execute_tool(
        self,
        *,
        user_id: str,
        tool_id: str,
        request: ExecuteToolRequest,
    ) -> ExecuteToolResponse:
        tool = await self.tool_by_id(tool_id)
        if not tool.enabled:
            raise ToolingInvalidRequestError("tool is disabled")
        metadata = _json_object(request.metadata, "metadata")
        started = time.monotonic()
        risk_result = _risk_result(tool, request.approved_by)

        if _requires_approval(tool) and request.approved_by is None:
            call_id = await self._insert_tool_call(
                tool_id=tool.id,
                status="waiting_approval",
                input=request.input,
                output={},
                risk_result=risk_result,
                approved_by=None,
                cost=None,
                latency_ms=None,
                error_message="approval required",
                metadata=metadata,
            )
            return ExecuteToolResponse(
                tool_call=await self._tool_call_by_id(call_id),
                output={},
                approval_required=True,
            )

        try:
            _validate_value(tool.input_schema, request.input, "input")
        except ToolingInvalidRequestError as error:
            call_id = await self._insert_tool_call(
                tool_id=tool.id,
                status="failed",
                input=request.input,
                output={},
                risk_result=risk_result,
                approved_by=request.approved_by,
                cost=None,
                latency_ms=_elapsed_ms(started),
                error_message=str(error),
                metadata=metadata,
            )
            await self._tool_call_by_id(call_id)
            raise

        output = _execute_mock(tool, request.input, user_id)
        try:
            _validate_value(tool.output_schema, output, "output")
        except ToolingInvalidRequestError as error:
            call_id = await self._insert_tool_call(
                tool_id=tool.id,
                status="failed",
                input=request.input,
                output=output,
                risk_result=risk_result,
                approved_by=request.approved_by,
                cost=None,
                latency_ms=_elapsed_ms(started),
                error_message=str(error),
                metadata=metadata,
            )
            await self._tool_call_by_id(call_id)
            raise

        call_id = await self._insert_tool_call(
            tool_id=tool.id,
            status="succeeded",
            input=request.input,
            output=output,
            risk_result=risk_result,
            approved_by=request.approved_by,
            cost="0",
            latency_ms=_elapsed_ms(started),
            error_message=None,
            metadata=metadata,
        )
        return ExecuteToolResponse(
            tool_call=await self._tool_call_by_id(call_id),
            output=output,
            approval_required=False,
        )

    async def list_tool_calls(self) -> list[ToolCallSummary]:
        return await self.repository.list_tool_calls()

    async def _insert_tool_call(
        self,
        *,
        tool_id: str,
        status: str,
        input: dict[str, Any],
        output: dict[str, Any],
        risk_result: dict[str, Any],
        approved_by: str | None,
        cost: str | None,
        latency_ms: int | None,
        error_message: str | None,
        metadata: dict[str, Any],
    ) -> str:
        return await self.repository.insert_tool_call(
            tool_id=tool_id,
            status=status,
            input=input,
            output=output,
            risk_result=risk_result,
            approved_by=approved_by,
            cost=cost,
            latency_ms=latency_ms,
            error_message=error_message,
            metadata=metadata,
        )

    async def _tool_call_by_id(self, tool_call_id: str) -> ToolCallSummary:
        tool_call = await self.repository.tool_call_by_id(tool_call_id)
        if tool_call is None:
            raise ToolingNotFoundError("tool call")
        return tool_call


def _execute_mock(tool: ToolSummary, input_value: dict[str, Any], user_id: str) -> dict[str, Any]:
    if tool.code == "knowledge_retrieval":
        return {
            "chunks": [
                {
                    "title": "Mock retrieval result",
                    "content": _string_input(input_value, "query", ""),
                    "score": 1.0,
                }
            ]
        }
    if tool.code == "feishu_notify":
        return {
            "delivery_id": f"mock-feishu-{tool.id}",
            "status": "mock_delivered",
            "chat_id": _string_input(input_value, "chat_id", "oc_pivot_training_demo"),
            "message": _string_input(input_value, "message", ""),
            "tool_call_id": "",
            "notification_id": "",
            "approval_required": False,
        }
    if tool.code == "media_generate_image":
        return {
            "job_id": f"mock-media-job-{tool.id}",
            "asset_id": f"mock-media-asset-{tool.id}",
            "preview_url": "/api/admin/media/assets/mock/preview",
            "status": "mocked",
            "mime_type": "image/svg+xml",
            "model": {"model_name": "demo-image-model"},
        }
    if tool.code == "github_repo_search":
        return {
            "repos": [
                {
                    "full_name": "pivot/ai-agent-foundation",
                    "private": True,
                    "default_branch": "main",
                    "description": "Pivot AI agent foundation POC repository.",
                },
                {
                    "full_name": "pivot/training-demo",
                    "private": False,
                    "default_branch": "main",
                    "description": "Demo training app content and examples.",
                },
            ],
            "query": _string_input(input_value, "query", ""),
        }
    if tool.code == "github_read_file":
        return {
            "repo": _string_input(input_value, "repo", "pivot/ai-agent-foundation"),
            "path": _string_input(input_value, "path", "README.md"),
            "reference": _string_input(input_value, "reference", "main"),
            "content": "# Pivot\n\nAI Agent Foundation POC repository.",
        }
    if tool.code == "github_write_placeholder":
        return {"status": "waiting_approval", "approval_required": True}
    return {"result": f"{tool.code} executed", "echo": input_value, "actor_user_id": user_id}


def _risk_result(tool: ToolSummary, approved_by: str | None) -> dict[str, Any]:
    return {
        "risk_level": tool.risk_level,
        "approval_policy": tool.approval_policy,
        "approval_required": _requires_approval(tool),
        "approved": approved_by is not None,
        "approved_by": approved_by,
    }


def _requires_approval(tool: ToolSummary) -> bool:
    return tool.risk_level == "high" and str(tool.approval_policy.get("mode", "manual")) != "auto"


def _validate_schema(schema: dict[str, Any], field: str) -> None:
    if not isinstance(schema, dict):
        raise ToolingInvalidRequestError(f"{field} must be a JSON object")


def _validate_value(schema: dict[str, Any], value: Any, label: str) -> None:
    schema_type = schema.get("type", "object")
    _validate_type(str(schema_type), value, label)
    if not isinstance(value, dict):
        return
    required = schema.get("required", [])
    if isinstance(required, list):
        for key in required:
            if isinstance(key, str) and key not in value:
                raise ToolingInvalidRequestError(f"{label}.{key} is required")
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        return
    for key, property_schema in properties.items():
        if key in value and isinstance(property_schema, dict):
            property_type = property_schema.get("type", "object")
            _validate_type(str(property_type), value[key], f"{label}.{key}")


def _validate_type(schema_type: str, value: Any, label: str) -> None:
    valid = {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "boolean": isinstance(value, bool),
    }.get(schema_type, True)
    if not valid:
        raise ToolingInvalidRequestError(f"{label} must be {schema_type}")


def _json_object(value: dict[str, Any] | None, field: str) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    raise ToolingInvalidRequestError(f"{field} must be a JSON object")


def _required_text(value: str, field: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise ToolingInvalidRequestError(f"{field} is required")
    return trimmed


def _normalize_code(value: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise ToolingInvalidRequestError("code is required")
    if not all(
        ("a" <= character <= "z") or character.isdigit() or character in {"_", "."}
        for character in trimmed
    ):
        raise ToolingInvalidRequestError(
            "code must use lowercase letters, digits, underscores, or dots"
        )
    return trimmed


def _normalize_permission_code(value: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise ToolingInvalidRequestError("permission_code is required")
    if ":" not in trimmed:
        raise ToolingInvalidRequestError(
            "permission_code must use colon-separated permission syntax"
        )
    return trimmed


def _normalize_tool_type(value: str) -> str:
    trimmed = value.strip()
    if trimmed not in TOOL_TYPES:
        raise ToolingInvalidRequestError(f"unsupported tool type: {trimmed}")
    return trimmed


def _normalize_risk_level(value: str) -> str:
    trimmed = value.strip()
    if trimmed not in RISK_LEVELS:
        raise ToolingInvalidRequestError(f"unsupported risk level: {trimmed}")
    return trimmed


def _clamp(value: int, lower: int, upper: int) -> int:
    return max(lower, min(value, upper))


def _elapsed_ms(started: float) -> int:
    return min(int((time.monotonic() - started) * 1000), 2_147_483_647)


def _string_input(input_value: dict[str, Any], key: str, fallback: str) -> str:
    value = input_value.get(key)
    return value if isinstance(value, str) else fallback
