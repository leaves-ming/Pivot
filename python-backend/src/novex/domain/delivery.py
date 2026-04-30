from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class DeliveryTemplateSummary(BaseModel):
    id: str
    code: str
    name: str
    version: str
    category: Optional[str]
    role_count: int
    app_count: int
    smoke_check_count: int
    manifest: Dict[str, Any]
    created_at: str
    updated_at: str


class TemplateValidationResult(BaseModel):
    valid: bool
    errors: List[str]
    warnings: List[str]
    capabilities: Dict[str, int]


class DeliveryApplySummary(BaseModel):
    id: str
    template_id: str
    template_code: str
    tenant_id: str
    mode: str
    status: str
    plan: Dict[str, Any]
    result: Dict[str, Any]
    manual_steps: List[Any]
    applied_by: Optional[str]
    created_at: str
    finished_at: Optional[str]


class DeliverySmokeCheck(BaseModel):
    name: str
    ok: bool
    detail: str


class DeliverySmokeRunSummary(BaseModel):
    id: str
    template_id: str
    template_code: str
    tenant_id: str
    apply_id: Optional[str]
    status: str
    checks: List[DeliverySmokeCheck]
    summary: Dict[str, Any]
    created_by: Optional[str]
    created_at: str


class ImportTemplateRequest(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    version: Optional[str] = None
    manifest: Optional[Dict[str, Any]] = None
    source_path: Optional[str] = None
    source_dir: Optional[str] = None


class ApplyTemplateRequest(BaseModel):
    template_id: Optional[str] = None
    target_tenant_code: Optional[str] = None
    target_tenant_name: Optional[str] = None
    create_tenant: Optional[bool] = None
    dry_run: Optional[bool] = None
    overrides: Optional[Dict[str, Any]] = None


class RunTemplateSmokeRequest(BaseModel):
    template_id: str
    apply_id: Optional[str] = None
    target_tenant_id: Optional[str] = None
    dry_run: Optional[bool] = None


class TemplateApplyResponse(BaseModel):
    apply: DeliveryApplySummary
    validation: TemplateValidationResult
    smoke: Optional[DeliverySmokeRunSummary]
