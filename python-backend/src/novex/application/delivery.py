from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from pivot.domain.delivery import (
    ApplyTemplateRequest,
    DeliveryApplySummary,
    DeliverySmokeRunSummary,
    DeliveryTemplateSummary,
    ImportTemplateRequest,
    RunTemplateSmokeRequest,
    TemplateApplyResponse,
    TemplateValidationResult,
)
from pivot.infrastructure.repositories.delivery import DeliveryRepository


class DeliveryNotFoundError(Exception):
    def __init__(self, resource: str) -> None:
        super().__init__(resource)
        self.resource = resource


class DeliveryInvalidRequestError(Exception):
    pass


class DeliveryApplicationService:
    def __init__(self, repository: DeliveryRepository) -> None:
        self.repository = repository

    async def list_templates(self) -> list[DeliveryTemplateSummary]:
        return await self.repository.list_templates()

    async def list_applies(self) -> list[DeliveryApplySummary]:
        return await self.repository.list_applies()

    async def list_smoke_runs(self) -> list[DeliverySmokeRunSummary]:
        return await self.repository.list_smoke_runs()

    async def import_template(self, request: ImportTemplateRequest) -> DeliveryTemplateSummary:
        manifest = _resolve_template_manifest(request)
        validation = validate_manifest(manifest)
        if not validation.valid:
            raise DeliveryInvalidRequestError(
                "template manifest failed validation: " + "; ".join(validation.errors)
            )
        code = normalize_code(request.code or str(manifest.get("code") or ""))
        name = required_text(request.name or str(manifest.get("name") or ""), "name")
        version = required_text(request.version or str(manifest.get("version") or ""), "version")
        return await self.repository.upsert_template(
            code=code,
            name=name,
            version=version,
            manifest=manifest,
        )

    async def validate_template(self, template_id: str) -> TemplateValidationResult:
        template = await self._template_by_id(template_id)
        return validate_manifest(template.manifest)

    async def dry_run(
        self,
        *,
        tenant_id: str,
        user_id: str,
        request: ApplyTemplateRequest,
    ) -> TemplateApplyResponse:
        return await self._apply_internal(
            tenant_id=tenant_id,
            user_id=user_id,
            request=request,
            dry_run=True,
        )

    async def apply(
        self,
        *,
        tenant_id: str,
        user_id: str,
        request: ApplyTemplateRequest,
    ) -> TemplateApplyResponse:
        if request.dry_run is True:
            return await self.dry_run(tenant_id=tenant_id, user_id=user_id, request=request)
        return await self._apply_internal(
            tenant_id=tenant_id,
            user_id=user_id,
            request=request,
            dry_run=False,
        )

    async def run_smoke(
        self,
        *,
        tenant_id: str,
        user_id: str,
        request: RunTemplateSmokeRequest,
    ) -> DeliverySmokeRunSummary:
        template = await self._template_by_id(request.template_id)
        target_tenant_id = request.target_tenant_id or tenant_id
        checks = await self.repository.delivery_smoke_checks(
            tenant_id=target_tenant_id,
            manifest=template.manifest,
            dry_run=bool(request.dry_run),
        )
        return await self._insert_smoke_run(
            template_id=template.id,
            tenant_id=target_tenant_id,
            apply_id=request.apply_id,
            user_id=user_id,
            checks=checks,
        )

    async def _apply_internal(
        self,
        *,
        tenant_id: str,
        user_id: str,
        request: ApplyTemplateRequest,
        dry_run: bool,
    ) -> TemplateApplyResponse:
        template_id = request.template_id
        if template_id is None:
            raise DeliveryInvalidRequestError("template_id is required")
        template = await self._template_by_id(template_id)
        manifest = _merge_overrides(template.manifest, request.overrides)
        validation = validate_manifest(manifest)
        target_tenant_id = await self._resolve_target_tenant(tenant_id, request, dry_run)
        plan = {"items": _build_plan(manifest, dry_run), "target_tenant_id": target_tenant_id}
        manual_steps = _list_items(manifest, "manual_steps")
        apply_id = await self.repository.insert_apply(
            template_id=template.id,
            tenant_id=target_tenant_id,
            mode="dry_run" if dry_run else "apply",
            status="running" if validation.valid else "failed",
            plan=plan,
            result={},
            manual_steps=manual_steps,
            applied_by=user_id,
        )
        if not validation.valid:
            await self.repository.finish_apply(
                apply_id=apply_id,
                status="failed",
                result={"errors": validation.errors, "warnings": validation.warnings},
            )
            apply = await self._apply_by_id(apply_id)
            return TemplateApplyResponse(apply=apply, validation=validation, smoke=None)

        result = (
            {"dry_run": True, "applied": False}
            if dry_run
            else await self.repository.apply_manifest(
                tenant_id=target_tenant_id,
                user_id=user_id,
                manifest=manifest,
            )
        )
        await self.repository.finish_apply(apply_id=apply_id, status="succeeded", result=result)
        smoke = None
        if not dry_run:
            smoke = await self._insert_smoke_run(
                template_id=template.id,
                tenant_id=target_tenant_id,
                apply_id=apply_id,
                user_id=user_id,
                checks=await self.repository.delivery_smoke_checks(
                    tenant_id=target_tenant_id,
                    manifest=manifest,
                    dry_run=False,
                ),
            )
        apply = await self._apply_by_id(apply_id)
        return TemplateApplyResponse(apply=apply, validation=validation, smoke=smoke)

    async def _template_by_id(self, template_id: str) -> DeliveryTemplateSummary:
        template = await self.repository.template_by_id(template_id)
        if template is None:
            raise DeliveryNotFoundError("template")
        return template

    async def _apply_by_id(self, apply_id: str) -> DeliveryApplySummary:
        apply = await self.repository.apply_by_id(apply_id)
        if apply is None:
            raise DeliveryNotFoundError("delivery apply")
        return apply

    async def _smoke_by_id(self, smoke_id: str) -> DeliverySmokeRunSummary:
        smoke = await self.repository.smoke_by_id(smoke_id)
        if smoke is None:
            raise DeliveryNotFoundError("delivery smoke run")
        return smoke

    async def _insert_smoke_run(
        self,
        *,
        template_id: str,
        tenant_id: str,
        apply_id: str | None,
        user_id: str,
        checks: list[dict[str, Any]],
    ) -> DeliverySmokeRunSummary:
        passed = sum(1 for check in checks if bool(check.get("ok")))
        failed = len(checks) - passed
        smoke_id = await self.repository.insert_smoke_run(
            template_id=template_id,
            tenant_id=tenant_id,
            apply_id=apply_id,
            status="succeeded" if failed == 0 else "failed",
            checks=checks,
            summary={"passed": passed, "failed": failed, "total": len(checks)},
            created_by=user_id,
        )
        return await self._smoke_by_id(smoke_id)

    async def _resolve_target_tenant(
        self,
        tenant_id: str,
        request: ApplyTemplateRequest,
        dry_run: bool,
    ) -> str:
        if request.create_tenant:
            code = normalize_code(
                request.target_tenant_code
                or _raise_invalid("target_tenant_code is required when create_tenant is true")
            )
            if dry_run:
                return tenant_id
            name = request.target_tenant_name or code
            return await self.repository.upsert_target_tenant(code=code, name=name)
        return tenant_id


def validate_manifest(manifest: dict[str, Any]) -> TemplateValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    if manifest.get("schema_version") != "delivery.template.v1":
        errors.append("schema_version must be delivery.template.v1")
    for key in ("roles", "apps", "smoke_checks"):
        if not isinstance(manifest.get(key), list):
            errors.append(f"{key} must be an array")
    if not _array_items(manifest, "model_routes"):
        warnings.append("template does not declare model routes")
    return TemplateValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        capabilities={
            "roles": len(_array_items(manifest, "roles")),
            "apps": len(_array_items(manifest, "apps")),
            "secrets": len(_array_items(manifest, "secrets")),
            "identity_providers": len(_array_items(manifest, "identity_providers")),
            "datasets": len(_array_items(manifest, "datasets")),
            "knowledge_imports": len(_array_items(manifest, "knowledge_imports")),
            "model_routes": len(_array_items(manifest, "model_routes")),
            "skills": len(_array_items(manifest, "skills")),
            "tools": len(_array_items(manifest, "tools")),
            "connectors": len(_array_items(manifest, "connectors")),
            "plugins": len(_array_items(manifest, "plugins")),
            "triggers": len(_array_items(manifest, "triggers")),
            "eval_cases": sum(
                len(_array_items(eval_set, "cases"))
                for eval_set in _array_items(manifest, "eval_sets")
            ),
            "smoke_checks": len(_string_array(manifest, "smoke_checks")),
        },
    )


def normalize_code(value: str) -> str:
    code = value.strip().lower()
    if not code or not all(
        character.isascii()
        and (character.islower() or character.isdigit() or character in {"_", "-"})
        for character in code
    ):
        raise DeliveryInvalidRequestError(
            "code must use lowercase letters, digits, hyphens, or underscores"
        )
    return code


def required_text(value: str, field: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise DeliveryInvalidRequestError(f"{field} is required")
    return trimmed


def _merge_overrides(
    manifest: dict[str, Any],
    overrides: dict[str, Any] | None,
) -> dict[str, Any]:
    merged = copy.deepcopy(manifest)
    if overrides is None:
        return merged
    for key, value in overrides.items():
        merged[key] = value
    return merged


def _build_plan(manifest: dict[str, Any], dry_run: bool) -> list[dict[str, str]]:
    mode = "dry_run" if dry_run else "apply"
    plan: list[dict[str, str]] = []
    for field, action, key in (
        ("roles", "upsert_role", "code"),
        ("secrets", "record_secret_requirement", "key"),
        ("identity_providers", "upsert_identity_provider", "name"),
        ("datasets", "upsert_dataset", "code"),
        ("knowledge_imports", "stage_knowledge_import", "dataset_code"),
        ("apps", "upsert_app", "code"),
        ("skills", "upsert_skill", "code"),
        ("tools", "upsert_tool", "code"),
        ("connectors", "upsert_connector", "code"),
        ("plugins", "install_plugin", "code"),
        ("triggers", "upsert_trigger", "code"),
        ("eval_sets", "upsert_eval_set", "code"),
    ):
        for value in _array_items(manifest, field):
            plan.append(
                {
                    "action": action,
                    "target": str(value.get(key) or "unknown"),
                    "mode": mode,
                    "detail": "idempotent upsert",
                }
            )
    plan.append(
        {
            "action": "write_tenant_delivery_config",
            "target": "sys_tenant.metadata.delivery",
            "mode": mode,
            "detail": "branding, menus, prompts, and frontend template config",
        }
    )
    return plan


def _resolve_template_manifest(request: ImportTemplateRequest) -> dict[str, Any]:
    source = request.source_path or request.source_dir
    if source and request.manifest is not None:
        raise DeliveryInvalidRequestError(
            "provide either source_path/source_dir or manifest, not both"
        )
    if source:
        return _read_template_manifest(source)
    if request.manifest is None:
        raise DeliveryInvalidRequestError("manifest or source_path is required")
    return request.manifest


def _read_template_manifest(source: str) -> dict[str, Any]:
    relative = _clean_template_source_path(source)
    root = _locate_templates_root()
    candidate = root / relative
    if candidate.suffix != ".json":
        candidate = candidate / "template.json"
    try:
        root = root.resolve(strict=True)
        candidate = candidate.resolve(strict=True)
    except FileNotFoundError as error:
        raise DeliveryInvalidRequestError(f"template source was not found: {source}") from error
    if not candidate.is_relative_to(root):
        raise DeliveryInvalidRequestError("template source must stay under templates/")
    try:
        decoded = json.loads(candidate.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise DeliveryInvalidRequestError(f"template JSON error: {error}") from error
    if not isinstance(decoded, dict):
        raise DeliveryInvalidRequestError("template manifest must be a JSON object")
    return decoded


def _clean_template_source_path(source: str) -> Path:
    source = source.strip()
    if not source:
        raise DeliveryInvalidRequestError("template source_path is required")
    path = Path(source)
    if path.is_absolute():
        raise DeliveryInvalidRequestError("template source_path must be relative to templates/")
    clean = Path()
    for part in path.parts:
        if part in {"", ".", ".."}:
            raise DeliveryInvalidRequestError(
                "template source_path cannot contain ., .., or root components"
            )
        clean /= part
    return clean


def _locate_templates_root() -> Path:
    cursor = Path.cwd().resolve()
    for candidate in [cursor, *cursor.parents]:
        templates = candidate / "templates"
        if (templates / "README.md").is_file():
            return templates
    raise DeliveryInvalidRequestError(
        "templates/ directory was not found from current working directory"
    )


def _array_items(value: dict[str, Any], field: str) -> list[dict[str, Any]]:
    items = value.get(field)
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _list_items(value: dict[str, Any], field: str) -> list[Any]:
    items = value.get(field)
    return items if isinstance(items, list) else []


def _string_array(value: dict[str, Any], field: str) -> list[str]:
    items = value.get(field)
    if not isinstance(items, list):
        return []
    return [item.strip() for item in items if isinstance(item, str) and item.strip()]


def _raise_invalid(message: str) -> str:
    raise DeliveryInvalidRequestError(message)
