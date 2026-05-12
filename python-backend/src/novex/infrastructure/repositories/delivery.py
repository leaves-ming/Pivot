from __future__ import annotations

import json
from typing import Any, Mapping, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.delivery import (
    DeliveryApplySummary,
    DeliverySmokeCheck,
    DeliverySmokeRunSummary,
    DeliveryTemplateSummary,
)
from pivot.infrastructure.repositories.base import Repository, json_object

TEMPLATE_SELECT_SQL = """
    SELECT
        template.id::text AS id,
        template.code,
        template.name,
        template.version,
        template.manifest->>'category' AS category,
        COALESCE(jsonb_array_length(template.manifest->'roles'), 0)::bigint AS role_count,
        COALESCE(jsonb_array_length(template.manifest->'apps'), 0)::bigint AS app_count,
        COALESCE(jsonb_array_length(template.manifest->'smoke_checks'), 0)::bigint
            AS smoke_check_count,
        template.manifest,
        template.created_at::text AS created_at,
        template.updated_at::text AS updated_at
    FROM ai_template template
"""

APPLY_SELECT_SQL = """
    SELECT
        apply.id::text AS id,
        apply.template_id::text AS template_id,
        template.code AS template_code,
        apply.tenant_id::text AS tenant_id,
        apply.mode,
        apply.status,
        apply.plan,
        apply.result,
        apply.manual_steps,
        apply.applied_by::text AS applied_by,
        apply.created_at::text AS created_at,
        apply.finished_at::text AS finished_at
    FROM ai_delivery_apply apply
    JOIN ai_template template
        ON template.id = apply.template_id
    WHERE apply.tenant_id = CAST(:tenant_id AS uuid)
"""

SMOKE_SELECT_SQL = """
    SELECT
        smoke.id::text AS id,
        smoke.template_id::text AS template_id,
        template.code AS template_code,
        smoke.tenant_id::text AS tenant_id,
        smoke.apply_id::text AS apply_id,
        smoke.status,
        smoke.checks,
        smoke.summary,
        smoke.created_by::text AS created_by,
        smoke.created_at::text AS created_at
    FROM ai_delivery_smoke_run smoke
    JOIN ai_template template
        ON template.id = smoke.template_id
    WHERE smoke.tenant_id = CAST(:tenant_id AS uuid)
"""


class DeliveryRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: Optional[str] = None) -> None:
        super().__init__(session, tenant_id)

    async def list_templates(self) -> list[DeliveryTemplateSummary]:
        result = await self.session.execute(
            text(
                f"""
                {TEMPLATE_SELECT_SQL}
                ORDER BY template.code ASC
                """
            )
        )
        return [_template_from_row(row) for row in result.mappings().all()]

    async def template_by_id(self, template_id: str) -> DeliveryTemplateSummary | None:
        result = await self.session.execute(
            text(
                f"""
                {TEMPLATE_SELECT_SQL}
                WHERE template.id = CAST(:template_id AS uuid)
                LIMIT 1
                """
            ),
            {"template_id": template_id},
        )
        row = result.mappings().first()
        return _template_from_row(row) if row is not None else None

    async def upsert_template(
        self,
        *,
        code: str,
        name: str,
        version: str,
        manifest: dict[str, Any],
    ) -> DeliveryTemplateSummary:
        result = await self.session.execute(
            text(
                """
                WITH upserted AS (
                    INSERT INTO ai_template (code, name, version, manifest)
                    VALUES (:code, :name, :version, CAST(:manifest AS jsonb))
                    ON CONFLICT (code)
                    DO UPDATE SET
                        name = EXCLUDED.name,
                        version = EXCLUDED.version,
                        manifest = EXCLUDED.manifest,
                        updated_at = now()
                    RETURNING *
                )
                SELECT
                    id::text AS id,
                    code,
                    name,
                    version,
                    manifest->>'category' AS category,
                    COALESCE(jsonb_array_length(manifest->'roles'), 0)::bigint AS role_count,
                    COALESCE(jsonb_array_length(manifest->'apps'), 0)::bigint AS app_count,
                    COALESCE(jsonb_array_length(manifest->'smoke_checks'), 0)::bigint
                        AS smoke_check_count,
                    manifest,
                    created_at::text AS created_at,
                    updated_at::text AS updated_at
                FROM upserted
                """
            ),
            {
                "code": code,
                "name": name,
                "version": version,
                "manifest": json.dumps(manifest),
            },
        )
        return _template_from_row(result.mappings().one())

    async def list_applies(self) -> list[DeliveryApplySummary]:
        result = await self.session.execute(
            text(
                f"""
                {APPLY_SELECT_SQL}
                ORDER BY apply.created_at DESC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        for row in rows:
            guard.assert_row(row)
        return [_apply_from_row(row) for row in rows]

    async def apply_by_id(self, apply_id: str) -> DeliveryApplySummary | None:
        result = await self.session.execute(
            text(
                f"""
                {APPLY_SELECT_SQL}
                  AND apply.id = CAST(:apply_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "apply_id": apply_id},
        )
        row = result.mappings().first()
        if row is None:
            return None
        self.require_tenant_guard().assert_row(row)
        return _apply_from_row(row)

    async def insert_apply(
        self,
        *,
        template_id: str,
        tenant_id: str,
        mode: str,
        status: str,
        plan: dict[str, Any],
        result: dict[str, Any],
        manual_steps: list[Any],
        applied_by: str,
    ) -> str:
        insert = await self.session.execute(
            text(
                """
                INSERT INTO ai_delivery_apply (
                    template_id,
                    tenant_id,
                    mode,
                    status,
                    plan,
                    result,
                    manual_steps,
                    applied_by
                )
                VALUES (
                    CAST(:template_id AS uuid),
                    CAST(:tenant_id AS uuid),
                    :mode,
                    :status,
                    CAST(:plan AS jsonb),
                    CAST(:result AS jsonb),
                    CAST(:manual_steps AS jsonb),
                    CAST(:applied_by AS uuid)
                )
                RETURNING id::text
                """
            ),
            {
                "template_id": template_id,
                "tenant_id": tenant_id,
                "mode": mode,
                "status": status,
                "plan": json.dumps(plan),
                "result": json.dumps(result),
                "manual_steps": json.dumps(manual_steps),
                "applied_by": applied_by,
            },
        )
        value = insert.scalar_one_or_none()
        if value is None:
            raise ValueError("delivery apply insert did not return id")
        return str(value)

    async def finish_apply(
        self,
        *,
        apply_id: str,
        status: str,
        result: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_delivery_apply
                SET status = :status,
                    result = CAST(:result AS jsonb),
                    finished_at = now()
                WHERE id = CAST(:apply_id AS uuid)
                """
            ),
            {"apply_id": apply_id, "status": status, "result": json.dumps(result)},
        )

    async def upsert_target_tenant(self, *, code: str, name: str) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO sys_tenant (code, name, metadata)
                VALUES (:code, :name, jsonb_build_object('created_by_delivery', true))
                ON CONFLICT (code)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    updated_at = now()
                RETURNING id::text
                """
            ),
            {"code": code, "name": name},
        )
        tenant_id = result.scalar_one_or_none()
        if tenant_id is None:
            raise ValueError("target tenant upsert did not return id")
        return str(tenant_id)

    async def apply_manifest(
        self,
        *,
        tenant_id: str,
        user_id: str,
        manifest: dict[str, Any],
    ) -> dict[str, Any]:
        await self._apply_tenant_config(tenant_id, manifest)
        secret_requirements = await self._apply_secret_requirements(tenant_id, manifest)
        identity_providers = await self._apply_identity_providers(tenant_id, manifest)
        roles = await self._apply_roles(tenant_id, manifest)
        datasets = await self._apply_datasets(tenant_id, manifest)
        knowledge_imports = await self._apply_knowledge_imports(tenant_id, user_id, manifest)
        apps_result = await self._apply_apps(tenant_id, user_id, manifest)
        skills = await self._apply_skills(tenant_id, manifest)
        tools = await self._apply_tools(tenant_id, manifest)
        connectors = await self._apply_connectors(tenant_id, manifest)
        agents = await self._apply_agents(tenant_id, manifest)
        plugins = await self._apply_plugins(tenant_id, user_id, manifest)
        triggers = await self._apply_triggers(tenant_id, manifest)
        eval_cases = await self._apply_eval_sets(tenant_id, manifest)
        return {
            "roles": roles,
            "secret_requirements": secret_requirements,
            "identity_providers": identity_providers,
            "datasets": datasets,
            "knowledge_imports": knowledge_imports,
            "apps": apps_result["apps"],
            "app_route_metadata": apps_result["route_metadata"],
            "rollout_evidence": apps_result["rollout_evidence"],
            "skills": skills,
            "tools": tools,
            "connectors": connectors,
            "agents": agents,
            "plugins": plugins,
            "triggers": triggers,
            "eval_cases": eval_cases,
        }

    async def _apply_tenant_config(self, tenant_id: str, manifest: dict[str, Any]) -> None:
        delivery_config = {
            "template": {
                "schema_version": manifest.get("schema_version"),
                "category": manifest.get("category"),
                "code": manifest.get("code"),
                "name": manifest.get("name"),
                "version": manifest.get("version"),
            },
            "branding": _json_object(manifest.get("branding")),
            "menus": _list_items(manifest, "menus"),
            "prompts": _list_items(manifest, "prompts"),
            "frontend": _json_object(manifest.get("frontend")),
        }
        await self.session.execute(
            text(
                """
                UPDATE sys_tenant
                SET metadata = metadata || jsonb_build_object('delivery', CAST(:config AS jsonb)),
                    updated_at = now()
                WHERE id = CAST(:tenant_id AS uuid)
                """
            ),
            {"tenant_id": tenant_id, "config": json.dumps(delivery_config)},
        )

    async def _apply_secret_requirements(
        self,
        tenant_id: str,
        manifest: dict[str, Any],
    ) -> int:
        secrets = _array_items(manifest, "secrets")
        if not secrets:
            return 0
        summary = [
            {
                "key": _optional_value_str(secret, "key") or "unnamed",
                "scope": _optional_value_str(secret, "scope") or "tenant",
                "configured": _optional_bool(secret, "configured")
                if _optional_bool(secret, "configured") is not None
                else _optional_value_str(secret, "masked_value") is not None,
                "masked_value": _optional_value_str(secret, "masked_value") or "********",
            }
            for secret in secrets
        ]
        await self.session.execute(
            text(
                """
                UPDATE sys_tenant
                SET metadata = metadata || jsonb_build_object(
                        'delivery_secret_requirements',
                        CAST(:summary AS jsonb)
                    ),
                    updated_at = now()
                WHERE id = CAST(:tenant_id AS uuid)
                """
            ),
            {"tenant_id": tenant_id, "summary": json.dumps(summary)},
        )
        return len(summary)

    async def _apply_roles(self, tenant_id: str, manifest: dict[str, Any]) -> int:
        count = 0
        for role in _array_items(manifest, "roles"):
            code = _normalize_code(_required_str(role, "code"))
            await self.session.execute(
                text(
                    """
                    INSERT INTO sys_tenant_role (
                        tenant_id,
                        code,
                        name,
                        permission_codes,
                        metadata
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        :code,
                        :name,
                        :permission_codes,
                        jsonb_build_object('source', 'delivery_template')
                    )
                    ON CONFLICT (tenant_id, code)
                    DO UPDATE SET
                        name = EXCLUDED.name,
                        permission_codes = EXCLUDED.permission_codes,
                        metadata = sys_tenant_role.metadata || EXCLUDED.metadata,
                        updated_at = now()
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "code": code,
                    "name": _optional_value_str(role, "name") or code,
                    "permission_codes": _string_array(role, "permissions"),
                },
            )
            count += 1
        return count

    async def _apply_identity_providers(
        self,
        tenant_id: str,
        manifest: dict[str, Any],
    ) -> int:
        count = 0
        for provider in _array_items(manifest, "identity_providers"):
            provider_type = _optional_value_str(provider, "provider_type") or "oidc"
            name = _optional_value_str(provider, "name") or provider_type
            existing = await self.session.execute(
                text(
                    """
                    SELECT id::text
                    FROM sys_identity_provider
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND provider_type = :provider_type
                      AND name = :name
                    LIMIT 1
                    """
                ),
                {"tenant_id": tenant_id, "provider_type": provider_type, "name": name},
            )
            provider_id = existing.scalar_one_or_none()
            params = {
                "tenant_id": tenant_id,
                "provider_type": provider_type,
                "name": name,
                "client_id": _optional_value_str(provider, "client_id"),
                "allowed_domains": _string_array(provider, "allowed_domains"),
                "tenant_policy": json.dumps(_json_object(provider.get("tenant_policy"))),
            }
            if provider_id is None:
                await self.session.execute(
                    text(
                        """
                        INSERT INTO sys_identity_provider (
                            tenant_id,
                            provider_type,
                            name,
                            client_id,
                            allowed_domains,
                            tenant_policy,
                            enabled
                        )
                        VALUES (
                            CAST(:tenant_id AS uuid),
                            :provider_type,
                            :name,
                            :client_id,
                            :allowed_domains,
                            CAST(:tenant_policy AS jsonb),
                            true
                        )
                        """
                    ),
                    params,
                )
            else:
                await self.session.execute(
                    text(
                        """
                        UPDATE sys_identity_provider
                        SET client_id = :client_id,
                            allowed_domains = :allowed_domains,
                            tenant_policy = CAST(:tenant_policy AS jsonb),
                            enabled = true,
                            updated_at = now()
                        WHERE tenant_id = CAST(:tenant_id AS uuid)
                          AND id = CAST(:provider_id AS uuid)
                          AND provider_type = :provider_type
                        """
                    ),
                    {**params, "provider_id": str(provider_id)},
                )
            count += 1
        return count

    async def _apply_datasets(self, tenant_id: str, manifest: dict[str, Any]) -> int:
        count = 0
        for dataset in _array_items(manifest, "datasets"):
            code = _normalize_code(_required_str(dataset, "code"))
            await self._upsert_dataset(
                tenant_id=tenant_id,
                user_id=None,
                code=code,
                name=_optional_value_str(dataset, "name") or code,
                description=_optional_value_str(dataset, "description"),
                visibility=_optional_value_str(dataset, "visibility") or "private",
                status=_optional_value_str(dataset, "status") or "draft",
            )
            count += 1
        return count

    async def _apply_knowledge_imports(
        self,
        tenant_id: str,
        user_id: str,
        manifest: dict[str, Any],
    ) -> int:
        count = 0
        for item in _array_items(manifest, "knowledge_imports"):
            dataset_code = _normalize_code(_required_str(item, "dataset_code"))
            dataset_id = await self._dataset_id_by_delivery_code(tenant_id, dataset_code)
            if dataset_id is None:
                dataset_id = await self._upsert_dataset(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    code=dataset_code,
                    name=_optional_value_str(item, "dataset_name") or dataset_code,
                    description=_optional_value_str(item, "description"),
                    visibility="private",
                    status="draft",
                )
            source_uri = _optional_value_str(item, "source_uri") or "manual://pending"
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_document (
                        tenant_id,
                        dataset_id,
                        title,
                        source_uri,
                        status,
                        metadata,
                        created_by
                    )
                    SELECT
                        CAST(:tenant_id AS uuid),
                        CAST(:dataset_id AS uuid),
                        :title,
                        :source_uri,
                        'uploaded',
                        CAST(:metadata AS jsonb),
                        CAST(:user_id AS uuid)
                    WHERE NOT EXISTS (
                        SELECT 1
                        FROM ai_document
                        WHERE tenant_id = CAST(:tenant_id AS uuid)
                          AND dataset_id = CAST(:dataset_id AS uuid)
                          AND source_uri = :source_uri
                    )
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "dataset_id": dataset_id,
                    "title": _optional_value_str(item, "title") or source_uri,
                    "source_uri": source_uri,
                    "metadata": json.dumps(
                        {
                            "source": "delivery_wizard",
                            "requires_parse": True,
                            "description": _optional_value_str(item, "description"),
                        }
                    ),
                    "user_id": user_id,
                },
            )
            count += 1
        return count

    async def _apply_apps(
        self,
        tenant_id: str,
        user_id: str,
        manifest: dict[str, Any],
    ) -> dict[str, int]:
        app_count = 0
        route_metadata = 0
        rollout_evidence = 0
        brand = _json_object(manifest.get("branding"))
        frontend = _json_object(manifest.get("frontend"))
        for app in _array_items(manifest, "apps"):
            code = _normalize_code(_required_str(app, "code"))
            entry_url = _optional_value_str(app, "entry_url") or f"/{code}"
            frontend_routes = frontend.get("routes")
            default_config = {
                "entry_url": entry_url,
                "delivery": {
                    "template": manifest.get("category"),
                    "template_code": manifest.get("code"),
                    "frontend": frontend,
                    "route_metadata": {
                        "workspace": frontend.get("workspace"),
                        "routes": frontend_routes if isinstance(frontend_routes, list) else [],
                        "app_code": code,
                        "app_type": _optional_value_str(app, "type") or "chat",
                    },
                },
            }
            app_id = await self._upsert_app(
                tenant_id=tenant_id,
                user_id=user_id,
                code=code,
                name=_optional_value_str(app, "name") or code,
                app_type=_optional_value_str(app, "type") or "chat",
                brand=brand,
                default_config=default_config,
            )
            await self._bind_app_roles(tenant_id, user_id, app_id, app)
            await self._bind_app_dataset(tenant_id, user_id, app_id, app)
            release_id = await self._publish_app(app_id, user_id, app, manifest)
            rollout_evidence += await self._record_app_release_rollout(
                tenant_id=tenant_id,
                user_id=user_id,
                app_id=app_id,
                release_id=release_id,
                app_name=_optional_value_str(app, "name") or code,
                manifest=manifest,
            )
            app_count += 1
            route_metadata += 1
        return {
            "apps": app_count,
            "route_metadata": route_metadata,
            "rollout_evidence": rollout_evidence,
        }

    async def _apply_skills(self, tenant_id: str, manifest: dict[str, Any]) -> int:
        count = 0
        for skill in _array_items(manifest, "skills"):
            code = _normalize_code(_required_str(skill, "code"))
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_skill (tenant_id, code, name, description, enabled)
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        :code,
                        :name,
                        :description,
                        true
                    )
                    ON CONFLICT (tenant_id, code)
                    DO UPDATE SET
                        name = EXCLUDED.name,
                        description = EXCLUDED.description,
                        enabled = true,
                        updated_at = now()
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "code": code,
                    "name": _optional_value_str(skill, "name") or code,
                    "description": _optional_value_str(skill, "description"),
                },
            )
            count += 1
        return count

    async def _apply_tools(self, tenant_id: str, manifest: dict[str, Any]) -> int:
        count = 0
        for tool in _array_items(manifest, "tools"):
            code = _normalize_code(_required_str(tool, "code"))
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_tool (
                        tenant_id,
                        code,
                        name,
                        tool_type,
                        input_schema,
                        output_schema,
                        permission_code,
                        risk_level,
                        approval_policy,
                        enabled,
                        metadata
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        :code,
                        :name,
                        :tool_type,
                        CAST(:input_schema AS jsonb),
                        CAST(:output_schema AS jsonb),
                        :permission_code,
                        :risk_level,
                        CAST(:approval_policy AS jsonb),
                        true,
                        jsonb_build_object('source', 'delivery_template')
                    )
                    ON CONFLICT (tenant_id, code)
                    DO UPDATE SET
                        name = EXCLUDED.name,
                        tool_type = EXCLUDED.tool_type,
                        input_schema = EXCLUDED.input_schema,
                        output_schema = EXCLUDED.output_schema,
                        permission_code = EXCLUDED.permission_code,
                        risk_level = EXCLUDED.risk_level,
                        approval_policy = EXCLUDED.approval_policy,
                        enabled = true,
                        metadata = ai_tool.metadata || EXCLUDED.metadata,
                        updated_at = now()
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "code": code,
                    "name": _optional_value_str(tool, "name") or code,
                    "tool_type": _optional_value_str(tool, "tool_type") or "function",
                    "input_schema": json.dumps(
                        _json_object(tool.get("input_schema"), {"type": "object"})
                    ),
                    "output_schema": json.dumps(
                        _json_object(tool.get("output_schema"), {"type": "object"})
                    ),
                    "permission_code": _optional_value_str(tool, "permission_code")
                    or "ai:tools:execute",
                    "risk_level": _optional_value_str(tool, "risk_level") or "low",
                    "approval_policy": json.dumps(
                        _json_object(tool.get("approval_policy"), {"mode": "auto"})
                    ),
                },
            )
            count += 1
        return count

    async def _apply_connectors(self, tenant_id: str, manifest: dict[str, Any]) -> int:
        count = 0
        for connector in _array_items(manifest, "connectors"):
            code = _normalize_code(_required_str(connector, "code"))
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_connector (
                        tenant_id,
                        code,
                        provider,
                        auth_type,
                        config_schema,
                        enabled
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        :code,
                        :provider,
                        :auth_type,
                        CAST(:config_schema AS jsonb),
                        true
                    )
                    ON CONFLICT (tenant_id, code)
                    DO UPDATE SET
                        provider = EXCLUDED.provider,
                        auth_type = EXCLUDED.auth_type,
                        config_schema = EXCLUDED.config_schema,
                        enabled = true,
                        updated_at = now()
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "code": code,
                    "provider": _optional_value_str(connector, "provider") or code,
                    "auth_type": _optional_value_str(connector, "auth_type") or "manual",
                    "config_schema": json.dumps(_json_object(connector.get("config_schema"))),
                },
            )
            count += 1
        return count

    async def _apply_agents(self, tenant_id: str, manifest: dict[str, Any]) -> int:
        count = 0
        tool_codes = [_normalize_code(code) for code in _codes(manifest, "tools")]
        skill_codes = [_normalize_code(code) for code in _codes(manifest, "skills")]
        prompt = _default_agent_prompt(manifest)
        for agent in _array_items(manifest, "agents"):
            code = _normalize_code(_required_str(agent, "code"))
            system_prompt = _optional_value_str(agent, "system_prompt") or prompt
            agent_id = await self._upsert_agent(
                tenant_id=tenant_id,
                code=code,
                name=_optional_value_str(agent, "name") or code,
                description=_optional_value_str(agent, "description"),
                system_prompt=system_prompt,
                metadata={
                    "source": "delivery_template",
                    "template_code": manifest.get("code"),
                    "frontend": _json_object(manifest.get("frontend")),
                },
            )
            await self._publish_agent_prompt(agent_id, system_prompt)
            await self._bind_agent_tools(agent_id, tool_codes)
            await self._bind_agent_skills(agent_id, skill_codes)
            await self._upsert_agent_policies(agent_id, manifest)
            count += 1
        return count

    async def _apply_plugins(self, tenant_id: str, user_id: str, manifest: dict[str, Any]) -> int:
        count = 0
        for plugin in _array_items(manifest, "plugins"):
            code = _normalize_code(_required_str(plugin, "code"))
            plugin_id = await self._upsert_plugin(code, _optional_value_str(plugin, "name") or code)
            version_id = await self._upsert_plugin_version(
                plugin_id,
                _optional_value_str(plugin, "version") or "0.1.0",
                plugin,
            )
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_plugin_installation (
                        tenant_id,
                        plugin_id,
                        plugin_version_id,
                        enabled,
                        permission_grants,
                        installed_by
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        CAST(:plugin_id AS uuid),
                        CAST(:version_id AS uuid),
                        true,
                        '{}'::jsonb,
                        CAST(:user_id AS uuid)
                    )
                    ON CONFLICT (tenant_id, plugin_id)
                    DO UPDATE SET
                        plugin_version_id = EXCLUDED.plugin_version_id,
                        enabled = true,
                        installed_by = EXCLUDED.installed_by,
                        installed_at = now()
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "plugin_id": plugin_id,
                    "version_id": version_id,
                    "user_id": user_id,
                },
            )
            count += 1
        return count

    async def _apply_triggers(self, tenant_id: str, manifest: dict[str, Any]) -> int:
        count = 0
        for trigger in _array_items(manifest, "triggers"):
            code = _normalize_code(_required_str(trigger, "code"))
            route_target = {
                **_json_object(trigger.get("route_target"), {"type": "job"}),
                "delivery_code": code,
            }
            existing = await self.session.execute(
                text(
                    """
                    SELECT id::text
                    FROM ai_trigger
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND route_target->>'delivery_code' = :code
                    LIMIT 1
                    """
                ),
                {"tenant_id": tenant_id, "code": code},
            )
            trigger_id = existing.scalar_one_or_none()
            params = {
                "tenant_id": tenant_id,
                "trigger_id": str(trigger_id) if trigger_id is not None else None,
                "source_type": _optional_value_str(trigger, "source_type") or "webhook",
                "route_target": json.dumps(route_target),
            }
            if trigger_id is None:
                await self.session.execute(
                    text(
                        """
                        INSERT INTO ai_trigger (tenant_id, source_type, route_target, enabled)
                        VALUES (
                            CAST(:tenant_id AS uuid),
                            :source_type,
                            CAST(:route_target AS jsonb),
                            true
                        )
                        """
                    ),
                    params,
                )
            else:
                await self.session.execute(
                    text(
                        """
                        UPDATE ai_trigger
                        SET source_type = :source_type,
                            route_target = CAST(:route_target AS jsonb),
                            enabled = true,
                            updated_at = now()
                        WHERE tenant_id = CAST(:tenant_id AS uuid)
                          AND id = CAST(:trigger_id AS uuid)
                        """
                    ),
                    params,
                )
            count += 1
        return count

    async def _apply_eval_sets(self, tenant_id: str, manifest: dict[str, Any]) -> int:
        count = 0
        for eval_set in _array_items(manifest, "eval_sets"):
            code = _normalize_code(_required_str(eval_set, "code"))
            dataset_id = await self._upsert_eval_dataset(
                tenant_id=tenant_id,
                code=code,
                name=_optional_value_str(eval_set, "name") or code,
                description=_optional_value_str(eval_set, "description"),
            )
            for case in _array_items(eval_set, "cases"):
                case_type = _optional_value_str(case, "case_type") or "intent"
                input_payload = _json_object(case.get("input"))
                expected = _json_object(case.get("expected"))
                await self.session.execute(
                    text(
                        """
                        INSERT INTO ai_eval_case (
                            eval_dataset_id,
                            case_type,
                            input,
                            expected,
                            metadata
                        )
                        SELECT
                            CAST(:dataset_id AS uuid),
                            :case_type,
                            CAST(:input AS jsonb),
                            CAST(:expected AS jsonb),
                            jsonb_build_object('delivery_hash', :delivery_hash)
                        WHERE NOT EXISTS (
                            SELECT 1
                            FROM ai_eval_case existing
                            WHERE existing.eval_dataset_id = CAST(:dataset_id AS uuid)
                              AND existing.metadata->>'delivery_hash' = :delivery_hash
                        )
                        """
                    ),
                    {
                        "dataset_id": dataset_id,
                        "case_type": case_type,
                        "input": json.dumps(input_payload),
                        "expected": json.dumps(expected),
                        "delivery_hash": _delivery_hash(code, case_type, input_payload, expected),
                    },
                )
                count += 1
        return count

    async def _upsert_dataset(
        self,
        *,
        tenant_id: str,
        user_id: str | None,
        code: str,
        name: str,
        description: str | None,
        visibility: str,
        status: str,
    ) -> str:
        existing = await self._dataset_id_by_delivery_code(tenant_id, code)
        if existing is not None:
            await self.session.execute(
                text(
                    """
                    UPDATE ai_dataset
                    SET name = :name,
                        description = :description,
                        visibility = :visibility,
                        status = :status,
                        updated_at = now()
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND id = CAST(:dataset_id AS uuid)
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "dataset_id": existing,
                    "name": name,
                    "description": description,
                    "visibility": visibility,
                    "status": status,
                },
            )
            return existing

        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_dataset (
                    tenant_id,
                    name,
                    description,
                    visibility,
                    status,
                    created_by,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :name,
                    :description,
                    :visibility,
                    :status,
                    CAST(:user_id AS uuid),
                    jsonb_build_object('delivery_code', :code)
                )
                RETURNING id::text
                """
            ),
            {
                "tenant_id": tenant_id,
                "name": name,
                "description": description,
                "visibility": visibility,
                "status": status,
                "user_id": user_id,
                "code": code,
            },
        )
        dataset_id = result.scalar_one_or_none()
        if dataset_id is None:
            raise ValueError("delivery dataset upsert did not return id")
        return str(dataset_id)

    async def _dataset_id_by_delivery_code(self, tenant_id: str, code: str) -> str | None:
        result = await self.session.execute(
            text(
                """
                SELECT id::text
                FROM ai_dataset
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND metadata->>'delivery_code' = :code
                LIMIT 1
                """
            ),
            {"tenant_id": tenant_id, "code": code},
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def _upsert_app(
        self,
        *,
        tenant_id: str,
        user_id: str,
        code: str,
        name: str,
        app_type: str,
        brand: dict[str, Any],
        default_config: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_app (
                    tenant_id,
                    code,
                    name,
                    app_type,
                    brand_config,
                    default_config,
                    visibility,
                    status,
                    created_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :code,
                    :name,
                    :app_type,
                    CAST(:brand AS jsonb),
                    CAST(:default_config AS jsonb),
                    'tenant',
                    'active',
                    CAST(:user_id AS uuid)
                )
                ON CONFLICT (tenant_id, code)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    app_type = EXCLUDED.app_type,
                    brand_config = EXCLUDED.brand_config,
                    default_config = ai_app.default_config || EXCLUDED.default_config,
                    visibility = EXCLUDED.visibility,
                    status = EXCLUDED.status,
                    updated_at = now()
                RETURNING id::text
                """
            ),
            {
                "tenant_id": tenant_id,
                "code": code,
                "name": name,
                "app_type": app_type,
                "brand": json.dumps(brand),
                "default_config": json.dumps(default_config),
                "user_id": user_id,
            },
        )
        app_id = result.scalar_one_or_none()
        if app_id is None:
            raise ValueError("delivery app upsert did not return id")
        return str(app_id)

    async def _bind_app_roles(
        self,
        tenant_id: str,
        user_id: str,
        app_id: str,
        app: dict[str, Any],
    ) -> None:
        for role_code in _string_array(app, "visible_roles"):
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_app_visible_role (tenant_id, app_id, role_id, created_by)
                    SELECT
                        CAST(:tenant_id AS uuid),
                        CAST(:app_id AS uuid),
                        role.id,
                        CAST(:user_id AS uuid)
                    FROM sys_tenant_role role
                    WHERE role.tenant_id = CAST(:tenant_id AS uuid)
                      AND role.code = :role_code
                    ON CONFLICT (app_id, role_id) DO NOTHING
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "app_id": app_id,
                    "user_id": user_id,
                    "role_code": role_code,
                },
            )

    async def _bind_app_dataset(
        self,
        tenant_id: str,
        user_id: str,
        app_id: str,
        app: dict[str, Any],
    ) -> None:
        dataset_code = _optional_value_str(app, "default_dataset")
        if dataset_code is None:
            return
        await self.session.execute(
            text(
                """
                INSERT INTO ai_app_dataset_binding (
                    tenant_id,
                    app_id,
                    dataset_id,
                    binding_type,
                    required,
                    created_by
                )
                SELECT
                    CAST(:tenant_id AS uuid),
                    CAST(:app_id AS uuid),
                    dataset.id,
                    'default',
                    true,
                    CAST(:user_id AS uuid)
                FROM ai_dataset dataset
                WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
                  AND dataset.metadata->>'delivery_code' = :dataset_code
                ON CONFLICT (app_id, dataset_id, binding_type) DO NOTHING
                """
            ),
            {
                "tenant_id": tenant_id,
                "app_id": app_id,
                "user_id": user_id,
                "dataset_code": dataset_code,
            },
        )

    async def _publish_app(
        self,
        app_id: str,
        user_id: str,
        app: dict[str, Any],
        manifest: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_app_release (
                    app_id,
                    version,
                    status,
                    config_snapshot,
                    published_at,
                    created_by
                )
                VALUES (
                    CAST(:app_id AS uuid),
                    'delivery-v1',
                    'published',
                    CAST(:snapshot AS jsonb),
                    now(),
                    CAST(:user_id AS uuid)
                )
                ON CONFLICT (app_id, version)
                DO UPDATE SET
                    status = 'published',
                    config_snapshot = EXCLUDED.config_snapshot,
                    published_at = now()
                RETURNING id::text
                """
            ),
            {
                "app_id": app_id,
                "user_id": user_id,
                "snapshot": json.dumps(
                    {
                        "app": app,
                        "frontend": manifest.get("frontend"),
                        "branding": manifest.get("branding"),
                        "delivery": {
                            "template_code": manifest.get("code"),
                            "template_name": manifest.get("name"),
                            "category": manifest.get("category"),
                        },
                    }
                ),
            },
        )
        release_id = result.scalar_one_or_none()
        if release_id is None:
            raise ValueError("delivery app release upsert did not return id")
        return str(release_id)

    async def _record_app_release_rollout(
        self,
        *,
        tenant_id: str,
        user_id: str,
        app_id: str,
        release_id: str,
        app_name: str,
        manifest: dict[str, Any],
    ) -> int:
        policy_id = await self._rollout_policy_id_for_release(tenant_id, release_id)
        rollout_config = _json_object(
            manifest.get("rollout"),
            {"strategy": "canary", "current_percentage": 100, "target_percentage": 100},
        )
        if policy_id is None:
            policy_id = await self._insert_rollout_policy(
                tenant_id=tenant_id,
                user_id=user_id,
                app_id=app_id,
                release_id=release_id,
                app_name=app_name,
                rollout_config=rollout_config,
                manifest=manifest,
            )
            event_type = "created"
            from_percentage = None
        else:
            await self._update_rollout_policy(
                tenant_id=tenant_id,
                policy_id=policy_id,
                rollout_config=rollout_config,
                manifest=manifest,
            )
            event_type = "advanced"
            from_percentage = 0
        await self.session.execute(
            text(
                """
                INSERT INTO ai_rollout_event (
                    tenant_id,
                    rollout_policy_id,
                    event_type,
                    from_percentage,
                    to_percentage,
                    reason,
                    evidence,
                    created_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:policy_id AS uuid),
                    :event_type,
                    :from_percentage,
                    :to_percentage,
                    'delivery template apply',
                    CAST(:evidence AS jsonb),
                    CAST(:user_id AS uuid)
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "policy_id": policy_id,
                "event_type": event_type,
                "from_percentage": from_percentage,
                "to_percentage": float(rollout_config.get("current_percentage", 100)),
                "evidence": json.dumps(
                    {
                        "source": "delivery_template",
                        "template_code": manifest.get("code"),
                        "app_release_id": release_id,
                    }
                ),
                "user_id": user_id,
            },
        )
        return 1

    async def _rollout_policy_id_for_release(
        self,
        tenant_id: str,
        release_id: str,
    ) -> str | None:
        result = await self.session.execute(
            text(
                """
                SELECT id::text
                FROM ai_rollout_policy
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND app_release_id = CAST(:release_id AS uuid)
                LIMIT 1
                """
            ),
            {"tenant_id": tenant_id, "release_id": release_id},
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def _insert_rollout_policy(
        self,
        *,
        tenant_id: str,
        user_id: str,
        app_id: str,
        release_id: str,
        app_name: str,
        rollout_config: dict[str, Any],
        manifest: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_rollout_policy (
                    tenant_id,
                    target_type,
                    app_id,
                    app_release_id,
                    name,
                    status,
                    strategy,
                    current_percentage,
                    target_percentage,
                    sticky_key,
                    cohort_rules,
                    guardrails,
                    metrics,
                    started_at,
                    created_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    'app_release',
                    CAST(:app_id AS uuid),
                    CAST(:release_id AS uuid),
                    :name,
                    'active',
                    :strategy,
                    :current_percentage,
                    :target_percentage,
                    :sticky_key,
                    CAST(:cohort_rules AS jsonb),
                    CAST(:guardrails AS jsonb),
                    CAST(:metrics AS jsonb),
                    now(),
                    CAST(:user_id AS uuid)
                )
                RETURNING id::text
                """
            ),
            _rollout_policy_params(
                tenant_id=tenant_id,
                user_id=user_id,
                app_id=app_id,
                release_id=release_id,
                app_name=app_name,
                rollout_config=rollout_config,
                manifest=manifest,
            ),
        )
        policy_id = result.scalar_one_or_none()
        if policy_id is None:
            raise ValueError("delivery rollout policy insert did not return id")
        return str(policy_id)

    async def _update_rollout_policy(
        self,
        *,
        tenant_id: str,
        policy_id: str,
        rollout_config: dict[str, Any],
        manifest: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_rollout_policy
                SET status = 'active',
                    strategy = :strategy,
                    current_percentage = :current_percentage,
                    target_percentage = :target_percentage,
                    sticky_key = :sticky_key,
                    cohort_rules = CAST(:cohort_rules AS jsonb),
                    guardrails = CAST(:guardrails AS jsonb),
                    metrics = CAST(:metrics AS jsonb),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:policy_id AS uuid)
                """
            ),
            {
                "tenant_id": tenant_id,
                "policy_id": policy_id,
                **_rollout_policy_update_params(rollout_config, manifest),
            },
        )

    async def _upsert_agent(
        self,
        *,
        tenant_id: str,
        code: str,
        name: str,
        description: str | None,
        system_prompt: str,
        metadata: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_agent (
                    tenant_id,
                    code,
                    name,
                    description,
                    system_prompt,
                    enabled,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :code,
                    :name,
                    :description,
                    :system_prompt,
                    true,
                    CAST(:metadata AS jsonb)
                )
                ON CONFLICT (tenant_id, code)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    system_prompt = EXCLUDED.system_prompt,
                    enabled = true,
                    metadata = ai_agent.metadata || EXCLUDED.metadata,
                    updated_at = now()
                RETURNING id::text
                """
            ),
            {
                "tenant_id": tenant_id,
                "code": code,
                "name": name,
                "description": description,
                "system_prompt": system_prompt,
                "metadata": json.dumps(metadata),
            },
        )
        agent_id = result.scalar_one_or_none()
        if agent_id is None:
            raise ValueError("delivery agent upsert did not return id")
        return str(agent_id)

    async def _publish_agent_prompt(self, agent_id: str, system_prompt: str) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_agent_prompt_version (
                    agent_id,
                    version,
                    system_prompt,
                    status,
                    published_at
                )
                VALUES (CAST(:agent_id AS uuid), 1, :system_prompt, 'published', now())
                ON CONFLICT (agent_id, version)
                DO UPDATE SET
                    system_prompt = EXCLUDED.system_prompt,
                    status = 'published',
                    published_at = now()
                """
            ),
            {"agent_id": agent_id, "system_prompt": system_prompt},
        )

    async def _bind_agent_tools(self, agent_id: str, tool_codes: list[str]) -> None:
        for tool_code in tool_codes:
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_agent_tool_binding (agent_id, tool_id, policy, enabled)
                    SELECT
                        CAST(:agent_id AS uuid),
                        tool.id,
                        jsonb_build_object('source', 'delivery_template'),
                        true
                    FROM ai_tool tool
                    JOIN ai_agent agent
                        ON agent.id = CAST(:agent_id AS uuid)
                       AND agent.tenant_id = tool.tenant_id
                    WHERE tool.code = :tool_code
                    ON CONFLICT (agent_id, tool_id)
                    DO UPDATE SET
                        policy = ai_agent_tool_binding.policy || EXCLUDED.policy,
                        enabled = true
                    """
                ),
                {"agent_id": agent_id, "tool_code": tool_code},
            )

    async def _bind_agent_skills(self, agent_id: str, skill_codes: list[str]) -> None:
        for skill_code in skill_codes:
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_agent_skill_binding (agent_id, skill_code, policy, enabled)
                    VALUES (
                        CAST(:agent_id AS uuid),
                        :skill_code,
                        jsonb_build_object('source', 'delivery_template'),
                        true
                    )
                    ON CONFLICT (agent_id, skill_code)
                    DO UPDATE SET
                        policy = ai_agent_skill_binding.policy || EXCLUDED.policy,
                        enabled = true
                    """
                ),
                {"agent_id": agent_id, "skill_code": skill_code},
            )

    async def _upsert_agent_policies(self, agent_id: str, manifest: dict[str, Any]) -> None:
        policies = (
            ("ai_agent_memory_policy", {"source": "delivery_template", "mode": "tenant_default"}),
            ("ai_agent_budget_policy", {"source": "delivery_template", "max_steps": 8}),
            (
                "ai_agent_model_route_policy",
                {
                    "source": "delivery_template",
                    "model_routes": _list_items(manifest, "model_routes"),
                },
            ),
        )
        for table, policy in policies:
            await self.session.execute(
                text(
                    f"""
                    INSERT INTO {table} (agent_id, policy)
                    VALUES (CAST(:agent_id AS uuid), CAST(:policy AS jsonb))
                    ON CONFLICT (agent_id)
                    DO UPDATE SET
                        policy = {table}.policy || EXCLUDED.policy,
                        updated_at = now()
                    """
                ),
                {"agent_id": agent_id, "policy": json.dumps(policy)},
            )

    async def _upsert_plugin(self, code: str, name: str) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_plugin (code, name, publisher)
                VALUES (:code, :name, 'delivery')
                ON CONFLICT (code)
                DO UPDATE SET name = EXCLUDED.name
                RETURNING id::text
                """
            ),
            {"code": code, "name": name},
        )
        plugin_id = result.scalar_one_or_none()
        if plugin_id is None:
            raise ValueError("delivery plugin upsert did not return id")
        return str(plugin_id)

    async def _upsert_plugin_version(
        self,
        plugin_id: str,
        version: str,
        manifest: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_plugin_version (plugin_id, version, manifest)
                VALUES (CAST(:plugin_id AS uuid), :version, CAST(:manifest AS jsonb))
                ON CONFLICT (plugin_id, version)
                DO UPDATE SET manifest = EXCLUDED.manifest
                RETURNING id::text
                """
            ),
            {"plugin_id": plugin_id, "version": version, "manifest": json.dumps(manifest)},
        )
        version_id = result.scalar_one_or_none()
        if version_id is None:
            raise ValueError("delivery plugin version upsert did not return id")
        return str(version_id)

    async def _upsert_eval_dataset(
        self,
        *,
        tenant_id: str,
        code: str,
        name: str,
        description: str | None,
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_eval_dataset (tenant_id, code, name, description)
                VALUES (CAST(:tenant_id AS uuid), :code, :name, :description)
                ON CONFLICT (tenant_id, code)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    updated_at = now()
                RETURNING id::text
                """
            ),
            {"tenant_id": tenant_id, "code": code, "name": name, "description": description},
        )
        dataset_id = result.scalar_one_or_none()
        if dataset_id is None:
            raise ValueError("delivery eval dataset upsert did not return id")
        return str(dataset_id)

    async def delivery_smoke_checks(
        self,
        *,
        tenant_id: str,
        manifest: dict[str, Any],
        dry_run: bool,
    ) -> list[dict[str, Any]]:
        checks: list[dict[str, Any]] = []
        for check in _string_array(manifest, "smoke_checks"):
            if check == "roles_exist":
                result = await self._count_check(
                    "roles_exist",
                    tenant_id,
                    "sys_tenant_role",
                    "code",
                    _codes(manifest, "roles"),
                    dry_run,
                )
            elif check == "menus_configured":
                result = await self._menus_check(tenant_id, manifest, dry_run)
            elif check == "permissions_configured":
                result = await self._permissions_check(tenant_id, manifest, dry_run)
            elif check == "model_routes_configured":
                result = await self._model_routes_check(tenant_id, manifest, dry_run)
            elif check == "dataset_exists":
                result = await self._count_check(
                    "dataset_exists",
                    tenant_id,
                    "ai_dataset",
                    "metadata->>'delivery_code'",
                    _codes(manifest, "datasets"),
                    dry_run,
                )
            elif check == "knowledge_retrievable":
                result = await self._knowledge_retrievable_check(tenant_id, manifest, dry_run)
            elif check in {"app_entry_available", "frontend_entry_available"}:
                result = await self._count_check(
                    "app_entry_available",
                    tenant_id,
                    "ai_app",
                    "code",
                    _codes(manifest, "apps"),
                    dry_run,
                )
            elif check == "skill_enabled":
                result = await self._count_check(
                    "skill_enabled",
                    tenant_id,
                    "ai_skill",
                    "code",
                    _codes(manifest, "skills"),
                    dry_run,
                )
            elif check == "tool_policy":
                result = await self._count_check(
                    "tool_policy",
                    tenant_id,
                    "ai_tool",
                    "code",
                    _codes(manifest, "tools"),
                    dry_run,
                )
            elif check == "connector_configured":
                result = await self._count_check(
                    "connector_configured",
                    tenant_id,
                    "ai_connector",
                    "code",
                    _codes(manifest, "connectors"),
                    dry_run,
                )
            elif check == "plugin_installed":
                result = await self._plugin_check(tenant_id, manifest, dry_run)
            elif check == "trigger_enabled":
                result = await self._trigger_check(tenant_id, manifest, dry_run)
            elif check == "eval_cases_seeded":
                result = await self._eval_check(tenant_id, manifest, dry_run)
            else:
                result = {"name": check, "ok": False, "detail": "unsupported smoke check"}
            checks.append(result)
        return checks

    async def _count_check(
        self,
        name: str,
        tenant_id: str,
        table: str,
        column: str,
        expected: list[str],
        dry_run: bool,
    ) -> dict[str, Any]:
        if not expected:
            return {"name": name, "ok": True, "detail": "no resources required"}
        if dry_run:
            return {
                "name": name,
                "ok": True,
                "detail": f"would check {len(expected)} expected resources",
            }
        qualified_column = column if column.startswith("resource.") else f"resource.{column}"
        result = await self.session.execute(
            text(
                f"""
                WITH expected AS (
                    SELECT value AS code
                    FROM jsonb_array_elements_text(CAST(:expected AS jsonb)) AS value
                )
                SELECT count(*)
                FROM {table} resource
                JOIN expected ON {qualified_column} = expected.code
                WHERE resource.tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {"tenant_id": tenant_id, "expected": json.dumps(expected)},
        )
        found = int(result.scalar_one_or_none() or 0)
        return {
            "name": name,
            "ok": found >= len(expected),
            "detail": f"found {found}/{len(expected)} expected resources",
        }

    async def _permissions_check(
        self,
        tenant_id: str,
        manifest: dict[str, Any],
        dry_run: bool,
    ) -> dict[str, Any]:
        expected = _codes(manifest, "roles")
        if dry_run:
            return {
                "name": "permissions_configured",
                "ok": True,
                "detail": f"would inspect {len(expected)} roles",
            }
        result = await self.session.execute(
            text(
                """
                WITH expected AS (
                    SELECT value AS code
                    FROM jsonb_array_elements_text(CAST(:expected AS jsonb)) AS value
                )
                SELECT count(*)
                FROM sys_tenant_role role
                JOIN expected ON role.code = expected.code
                WHERE role.tenant_id = CAST(:tenant_id AS uuid)
                  AND cardinality(role.permission_codes) > 0
                """
            ),
            {"tenant_id": tenant_id, "expected": json.dumps(expected)},
        )
        found = int(result.scalar_one_or_none() or 0)
        return {
            "name": "permissions_configured",
            "ok": found >= len(expected),
            "detail": f"found permissions on {found}/{len(expected)} roles",
        }

    async def _menus_check(
        self,
        tenant_id: str,
        manifest: dict[str, Any],
        dry_run: bool,
    ) -> dict[str, Any]:
        expected = _string_array(manifest, "menus")
        if not expected or dry_run:
            return {
                "name": "menus_configured",
                "ok": True,
                "detail": f"{len(expected)} menus expected",
            }
        result = await self.session.execute(
            text(
                """
                WITH expected AS (
                    SELECT value AS code
                    FROM jsonb_array_elements_text(CAST(:expected AS jsonb)) AS value
                )
                SELECT count(*)
                FROM sys_tenant tenant
                CROSS JOIN LATERAL jsonb_array_elements_text(
                        COALESCE(tenant.metadata->'delivery'->'menus', '[]'::jsonb)
                    ) AS menu(code)
                JOIN expected ON menu.code = expected.code
                WHERE tenant.id = CAST(:tenant_id AS uuid)
                """
            ),
            {"tenant_id": tenant_id, "expected": json.dumps(expected)},
        )
        found = int(result.scalar_one_or_none() or 0)
        return {
            "name": "menus_configured",
            "ok": found >= len(expected),
            "detail": f"found {found}/{len(expected)} menus",
        }

    async def _model_routes_check(
        self,
        tenant_id: str,
        manifest: dict[str, Any],
        dry_run: bool,
    ) -> dict[str, Any]:
        required = [
            {
                "task": _optional_value_str(route, "task"),
                "model_kind": _optional_value_str(route, "model_kind"),
            }
            for route in _array_items(manifest, "model_routes")
            if _optional_bool(route, "required") is True
        ]
        required = [
            route
            for route in required
            if route["task"] is not None and route["model_kind"] is not None
        ]
        if not required or dry_run:
            return {
                "name": "model_routes_configured",
                "ok": True,
                "detail": f"{len(required)} required model routes",
            }
        found = 0
        for route in required:
            result = await self.session.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM ai_model_route
                        WHERE tenant_id = CAST(:tenant_id AS uuid)
                          AND task = :task
                          AND model_kind = :model_kind
                          AND enabled = true
                    )
                    """
                ),
                {"tenant_id": tenant_id, "task": route["task"], "model_kind": route["model_kind"]},
            )
            if bool(result.scalar_one_or_none()):
                found += 1
        return {
            "name": "model_routes_configured",
            "ok": found == len(required),
            "detail": f"found {found}/{len(required)} required model routes",
        }

    async def _plugin_check(
        self,
        tenant_id: str,
        manifest: dict[str, Any],
        dry_run: bool,
    ) -> dict[str, Any]:
        codes = _codes(manifest, "plugins")
        if not codes or dry_run:
            return {
                "name": "plugin_installed",
                "ok": True,
                "detail": f"{len(codes)} plugins expected",
            }
        result = await self.session.execute(
            text(
                """
                WITH expected AS (
                    SELECT value AS code
                    FROM jsonb_array_elements_text(CAST(:expected AS jsonb)) AS value
                )
                SELECT count(*)
                FROM ai_plugin_installation installation
                JOIN ai_plugin plugin ON plugin.id = installation.plugin_id
                JOIN expected ON plugin.code = expected.code
                WHERE installation.tenant_id = CAST(:tenant_id AS uuid)
                  AND installation.enabled = true
                """
            ),
            {"tenant_id": tenant_id, "expected": json.dumps(codes)},
        )
        found = int(result.scalar_one_or_none() or 0)
        return {
            "name": "plugin_installed",
            "ok": found >= len(codes),
            "detail": f"found {found}/{len(codes)} plugins",
        }

    async def _knowledge_retrievable_check(
        self,
        tenant_id: str,
        manifest: dict[str, Any],
        dry_run: bool,
    ) -> dict[str, Any]:
        codes = _codes(manifest, "datasets")
        if not codes or dry_run:
            return {
                "name": "knowledge_retrievable",
                "ok": True,
                "detail": f"{len(codes)} datasets expected",
            }
        result = await self.session.execute(
            text(
                """
                WITH expected AS (
                    SELECT value AS code
                    FROM jsonb_array_elements_text(CAST(:expected AS jsonb)) AS value
                )
                SELECT count(*)
                FROM ai_chunk chunk
                JOIN ai_dataset dataset ON dataset.id = chunk.dataset_id
                JOIN expected ON dataset.metadata->>'delivery_code' = expected.code
                WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {"tenant_id": tenant_id, "expected": json.dumps(codes)},
        )
        chunks = int(result.scalar_one_or_none() or 0)
        return {
            "name": "knowledge_retrievable",
            "ok": chunks > 0,
            "detail": f"found {chunks} chunks in delivery datasets",
        }

    async def _trigger_check(
        self,
        tenant_id: str,
        manifest: dict[str, Any],
        dry_run: bool,
    ) -> dict[str, Any]:
        codes = _codes(manifest, "triggers")
        if not codes or dry_run:
            return {
                "name": "trigger_enabled",
                "ok": True,
                "detail": f"{len(codes)} triggers expected",
            }
        result = await self.session.execute(
            text(
                """
                WITH expected AS (
                    SELECT value AS code
                    FROM jsonb_array_elements_text(CAST(:expected AS jsonb)) AS value
                )
                SELECT count(*)
                FROM ai_trigger trig
                JOIN expected ON trig.route_target->>'delivery_code' = expected.code
                WHERE trig.tenant_id = CAST(:tenant_id AS uuid)
                  AND trig.enabled = true
                """
            ),
            {"tenant_id": tenant_id, "expected": json.dumps(codes)},
        )
        found = int(result.scalar_one_or_none() or 0)
        return {
            "name": "trigger_enabled",
            "ok": found >= len(codes),
            "detail": f"found {found}/{len(codes)} triggers",
        }

    async def _eval_check(
        self,
        tenant_id: str,
        manifest: dict[str, Any],
        dry_run: bool,
    ) -> dict[str, Any]:
        codes = _codes(manifest, "eval_sets")
        if not codes or dry_run:
            return {
                "name": "eval_cases_seeded",
                "ok": True,
                "detail": f"{len(codes)} eval sets expected",
            }
        result = await self.session.execute(
            text(
                """
                WITH expected AS (
                    SELECT value AS code
                    FROM jsonb_array_elements_text(CAST(:expected AS jsonb)) AS value
                )
                SELECT count(*)
                FROM ai_eval_dataset dataset
                JOIN ai_eval_case eval_case ON eval_case.eval_dataset_id = dataset.id
                JOIN expected ON dataset.code = expected.code
                WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {"tenant_id": tenant_id, "expected": json.dumps(codes)},
        )
        found = int(result.scalar_one_or_none() or 0)
        return {
            "name": "eval_cases_seeded",
            "ok": found > 0,
            "detail": f"found {found} eval cases across {len(codes)} sets",
        }

    async def list_smoke_runs(self) -> list[DeliverySmokeRunSummary]:
        result = await self.session.execute(
            text(
                f"""
                {SMOKE_SELECT_SQL}
                ORDER BY smoke.created_at DESC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        for row in rows:
            guard.assert_row(row)
        return [_smoke_from_row(row) for row in rows]

    async def smoke_by_id(self, smoke_id: str) -> DeliverySmokeRunSummary | None:
        result = await self.session.execute(
            text(
                f"""
                {SMOKE_SELECT_SQL}
                  AND smoke.id = CAST(:smoke_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "smoke_id": smoke_id},
        )
        row = result.mappings().first()
        if row is None:
            return None
        self.require_tenant_guard().assert_row(row)
        return _smoke_from_row(row)

    async def insert_smoke_run(
        self,
        *,
        template_id: str,
        tenant_id: str,
        apply_id: str | None,
        status: str,
        checks: list[dict[str, Any]],
        summary: dict[str, Any],
        created_by: str,
    ) -> str:
        insert = await self.session.execute(
            text(
                """
                INSERT INTO ai_delivery_smoke_run (
                    template_id,
                    tenant_id,
                    apply_id,
                    status,
                    checks,
                    summary,
                    created_by
                )
                VALUES (
                    CAST(:template_id AS uuid),
                    CAST(:tenant_id AS uuid),
                    CAST(:apply_id AS uuid),
                    :status,
                    CAST(:checks AS jsonb),
                    CAST(:summary AS jsonb),
                    CAST(:created_by AS uuid)
                )
                RETURNING id::text
                """
            ),
            {
                "template_id": template_id,
                "tenant_id": tenant_id,
                "apply_id": apply_id,
                "status": status,
                "checks": json.dumps(checks),
                "summary": json.dumps(summary),
                "created_by": created_by,
            },
        )
        value = insert.scalar_one_or_none()
        if value is None:
            raise ValueError("delivery smoke insert did not return id")
        return str(value)


def _template_from_row(row: Mapping[str, Any]) -> DeliveryTemplateSummary:
    return DeliveryTemplateSummary(
        id=str(row["id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        version=str(row["version"]),
        category=_optional_str(row.get("category")),
        role_count=int(row["role_count"]),
        app_count=int(row["app_count"]),
        smoke_check_count=int(row["smoke_check_count"]),
        manifest=json_object(row.get("manifest")),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _apply_from_row(row: Mapping[str, Any]) -> DeliveryApplySummary:
    return DeliveryApplySummary(
        id=str(row["id"]),
        template_id=str(row["template_id"]),
        template_code=str(row["template_code"]),
        tenant_id=str(row["tenant_id"]),
        mode=str(row["mode"]),
        status=str(row["status"]),
        plan=json_object(row.get("plan")),
        result=json_object(row.get("result")),
        manual_steps=_json_list(row.get("manual_steps")),
        applied_by=_optional_str(row.get("applied_by")),
        created_at=str(row["created_at"]),
        finished_at=_optional_str(row.get("finished_at")),
    )


def _smoke_from_row(row: Mapping[str, Any]) -> DeliverySmokeRunSummary:
    checks = [
        DeliverySmokeCheck.model_validate(item)
        for item in _json_list(row.get("checks"))
        if isinstance(item, dict)
    ]
    return DeliverySmokeRunSummary(
        id=str(row["id"]),
        template_id=str(row["template_id"]),
        template_code=str(row["template_code"]),
        tenant_id=str(row["tenant_id"]),
        apply_id=_optional_str(row.get("apply_id")),
        status=str(row["status"]),
        checks=checks,
        summary=json_object(row.get("summary")),
        created_by=_optional_str(row.get("created_by")),
        created_at=str(row["created_at"]),
    )


def _json_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        decoded = json.loads(value)
        if isinstance(decoded, list):
            return decoded
    raise ValueError("expected JSON array")


def _optional_str(value: object) -> str | None:
    return str(value) if value is not None else None


def _json_object(value: Any, default: dict[str, Any] | None = None) -> dict[str, Any]:
    if value is None:
        return dict(default or {})
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        decoded = json.loads(value)
        if isinstance(decoded, dict):
            return decoded
    return dict(default or {})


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


def _optional_value_str(value: dict[str, Any], field: str) -> str | None:
    raw = value.get(field)
    if not isinstance(raw, str):
        return None
    stripped = raw.strip()
    return stripped if stripped else None


def _optional_bool(value: dict[str, Any], field: str) -> bool | None:
    raw = value.get(field)
    return raw if isinstance(raw, bool) else None


def _required_str(value: dict[str, Any], field: str) -> str:
    raw = _optional_value_str(value, field)
    if raw is None:
        raise ValueError(f"{field} is required")
    return raw


def _normalize_code(value: str) -> str:
    code = value.strip().lower()
    if not code or not all(
        character.isascii()
        and (character.islower() or character.isdigit() or character in {"_", "-"})
        for character in code
    ):
        raise ValueError("code must use lowercase letters, digits, hyphens, or underscores")
    return code


def _codes(manifest: dict[str, Any], field: str) -> list[str]:
    return [
        code
        for item in _array_items(manifest, field)
        if (code := _optional_value_str(item, "code")) is not None
    ]


def _default_agent_prompt(manifest: dict[str, Any]) -> str:
    prompts = _array_items(manifest, "prompts")
    if prompts:
        text_value = _optional_value_str(prompts[0], "text")
        if text_value is not None:
            return text_value
    return "You are a Pivot delivery agent. Use approved tools and keep a complete trace."


def _delivery_hash(
    code: str,
    case_type: str,
    input_payload: dict[str, Any],
    expected: dict[str, Any],
) -> str:
    input_json = json.dumps(input_payload, sort_keys=True, separators=(",", ":"))
    expected_json = json.dumps(expected, sort_keys=True, separators=(",", ":"))
    return f"{code}:{case_type}:{input_json}:{expected_json}"


def _rollout_policy_params(
    *,
    tenant_id: str,
    user_id: str,
    app_id: str,
    release_id: str,
    app_name: str,
    rollout_config: dict[str, Any],
    manifest: dict[str, Any],
) -> dict[str, Any]:
    return {
        "tenant_id": tenant_id,
        "user_id": user_id,
        "app_id": app_id,
        "release_id": release_id,
        "name": f"{app_name} Delivery Rollout",
        **_rollout_policy_update_params(rollout_config, manifest),
    }


def _rollout_policy_update_params(
    rollout_config: dict[str, Any],
    manifest: dict[str, Any],
) -> dict[str, Any]:
    current_percentage = float(rollout_config.get("current_percentage", 100))
    target_percentage = float(rollout_config.get("target_percentage", 100))
    return {
        "strategy": str(rollout_config.get("strategy") or "canary"),
        "current_percentage": current_percentage,
        "target_percentage": target_percentage,
        "sticky_key": str(rollout_config.get("sticky_key") or "user_id"),
        "cohort_rules": json.dumps(_json_object(rollout_config.get("cohort_rules"))),
        "guardrails": json.dumps(_json_object(rollout_config.get("guardrails"))),
        "metrics": json.dumps(
            {
                "source": "delivery_template",
                "template_code": manifest.get("code"),
                "template_category": manifest.get("category"),
            }
        ),
    }
