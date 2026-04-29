from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel


class ToolSummary(BaseModel):
    id: str
    code: str
    name: str
    description: Optional[str]
    tool_type: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    permission_code: str
    risk_level: str
    approval_policy: Dict[str, Any]
    timeout_seconds: int
    metadata: Dict[str, Any]
    enabled: bool
    created_at: str
    updated_at: str


class ToolCallSummary(BaseModel):
    id: str
    tool_id: str
    tool_code: str
    tool_name: str
    status: str
    input: Dict[str, Any]
    output: Dict[str, Any]
    risk_result: Dict[str, Any]
    approved_by: Optional[str]
    cost: Optional[str]
    latency_ms: Optional[int]
    error_message: Optional[str]
    metadata: Dict[str, Any]
    created_at: str
    finished_at: Optional[str]


class CreateToolRequest(BaseModel):
    code: str
    name: str
    description: Optional[str] = None
    tool_type: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    permission_code: str
    risk_level: str
    approval_policy: Optional[Dict[str, Any]] = None
    timeout_seconds: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = None


class UpdateToolRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    tool_type: Optional[str] = None
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    permission_code: Optional[str] = None
    risk_level: Optional[str] = None
    approval_policy: Optional[Dict[str, Any]] = None
    timeout_seconds: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = None


class EnableToolRequest(BaseModel):
    enabled: bool


class ExecuteToolRequest(BaseModel):
    input: Dict[str, Any]
    approved_by: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class ExecuteToolResponse(BaseModel):
    tool_call: ToolCallSummary
    output: Dict[str, Any]
    approval_required: bool
