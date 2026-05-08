from __future__ import annotations

import json
from typing import Any, Mapping, cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.model import (
    ModelProfileRef,
    ModelProviderSummary,
    ModelRouteSummary,
    QuotaCheck,
    RateLimitCheck,
    ResolvedModelProfile,
    UsageSmokeResult,
    UsageWriteSummary,
)
from pivot.infrastructure.repositories.base import Repository, json_object

MOCK_TOKEN_METRIC = "ai.tokens.input"
MOCK_REQUEST_METRIC = "ai.requests"
MOCK_TOKEN_AMOUNT = 128
MOCK_REQUEST_AMOUNT = 1
USAGE_DIMENSIONS = [
    "tokens",
    "requests",
    "storage_bytes",
    "vector_rows",
    "tool_calls",
    "media_jobs",
]


class ModelRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def list_providers(self) -> list[ModelProviderSummary]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    provider.id::text AS id,
                    provider.provider_type,
                    provider.name,
                    provider.enabled
                FROM ai_model_provider provider
                WHERE provider.tenant_id = CAST(:tenant_id AS uuid)
                   OR provider.tenant_id IS NULL
                ORDER BY provider.created_at DESC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        return [ModelProviderSummary(**row) for row in result.mappings().all()]

    async def list_routes(self) -> list[ModelRouteSummary]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    route.id::text AS id,
                    route.task,
                    route.model_kind,
                    profile.model_name AS model_profile,
                    route.priority
                FROM ai_model_route route
                JOIN ai_model_profile profile ON profile.id = route.model_profile_id
                WHERE route.tenant_id = CAST(:tenant_id AS uuid)
                ORDER BY route.priority ASC, route.created_at DESC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        return [ModelRouteSummary(**row) for row in result.mappings().all()]

    async def resolve_model_profile(
        self,
        *,
        task: str,
        model_kind: str,
    ) -> ResolvedModelProfile | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    provider.provider_type,
                    deployment.id::text AS deployment_id,
                    profile.id::text AS model_profile_id,
                    profile.model_name,
                    profile.model_kind,
                    profile.cost_spec
                FROM ai_model_route route
                JOIN ai_model_profile profile ON profile.id = route.model_profile_id
                JOIN ai_model_deployment deployment ON deployment.id = profile.deployment_id
                JOIN ai_model_provider provider ON provider.id = deployment.provider_id
                WHERE route.tenant_id = CAST(:tenant_id AS uuid)
                  AND route.task = :task
                  AND route.model_kind = :model_kind
                  AND route.enabled = true
                  AND profile.enabled = true
                  AND deployment.enabled = true
                  AND provider.enabled = true
                ORDER BY route.priority ASC, route.created_at DESC
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "task": task, "model_kind": model_kind},
        )
        row = result.mappings().first()
        if row is None:
            return None
        return _resolved_profile_from_row(row)

    async def record_model_usage(
        self,
        *,
        profile: ModelProfileRef,
        task: str,
        input_units: int,
        output_units: int,
        estimated_cost: float | None,
        latency_ms: int | None,
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_model_usage (
                    tenant_id,
                    model_profile_id,
                    task,
                    input_units,
                    output_units,
                    estimated_cost,
                    latency_ms,
                    status,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:model_profile_id AS uuid),
                    :task,
                    :input_units,
                    :output_units,
                    :estimated_cost,
                    :latency_ms,
                    'success',
                    CAST(:metadata AS jsonb)
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "model_profile_id": profile.model_profile_id,
                "task": task,
                "input_units": input_units,
                "output_units": output_units,
                "estimated_cost": estimated_cost,
                "latency_ms": latency_ms,
                "metadata": json.dumps({"source": "mock", "provider_type": profile.provider_type}),
            },
        )
        model_usage_id = result.scalar_one_or_none()
        if model_usage_id is None:
            raise ValueError("model usage insert did not return id")
        return str(model_usage_id)

    async def run_mock_usage_flow(self, *, actor_user_id: str) -> UsageSmokeResult:
        await self._lock_usage_key()
        rate_policy = await self._ensure_rate_limit_policy()
        quota_policy = await self._ensure_quota_policy()
        token_usage = await self._write_usage(
            metric=MOCK_TOKEN_METRIC,
            amount=MOCK_TOKEN_AMOUNT,
            actor_user_id=actor_user_id,
        )
        request_usage = await self._write_usage(
            metric=MOCK_REQUEST_METRIC,
            amount=MOCK_REQUEST_AMOUNT,
            actor_user_id=actor_user_id,
        )
        quota = await self._check_quota(quota_policy)
        rate_limit = await self._check_rate_limit(rate_policy)
        return UsageSmokeResult(
            dimensions=USAGE_DIMENSIONS,
            written=[token_usage, request_usage],
            quota=quota,
            rate_limit=rate_limit,
        )

    async def _lock_usage_key(self) -> None:
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
            {"lock_key": f"sys_usage:{self.require_tenant_guard().tenant_id}"},
        )

    async def _ensure_quota_policy(self) -> Mapping[str, Any]:
        result = await self.session.execute(
            text(
                """
                SELECT id::text AS id, metric, limit_value, period
                FROM sys_quota_policy
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND scope_type = 'tenant'
                  AND scope_id IS NOT DISTINCT FROM CAST(:tenant_id AS uuid)
                  AND metric = :metric
                  AND period = 'day'
                ORDER BY created_at DESC
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "metric": MOCK_TOKEN_METRIC},
        )
        row = result.mappings().first()
        if row is not None:
            return cast(Mapping[str, Any], row)

        inserted = await self.session.execute(
            text(
                """
                INSERT INTO sys_quota_policy (
                    tenant_id,
                    scope_type,
                    scope_id,
                    metric,
                    limit_value,
                    period,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    'tenant',
                    CAST(:tenant_id AS uuid),
                    :metric,
                    1000000,
                    'day',
                    '{"source": "mock"}'::jsonb
                )
                RETURNING id::text AS id, metric, limit_value, period
                """
            ),
            {**self.tenant_bindings, "metric": MOCK_TOKEN_METRIC},
        )
        row = inserted.mappings().first()
        if row is None:
            raise ValueError("quota policy insert did not return row")
        return cast(Mapping[str, Any], row)

    async def _ensure_rate_limit_policy(self) -> Mapping[str, Any]:
        key_template = f"tenant:{self.require_tenant_guard().tenant_id}:ai.requests"
        result = await self.session.execute(
            text(
                """
                SELECT id::text AS id, key_template, limit_value, window_seconds
                FROM sys_rate_limit_policy
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND scope_type = 'tenant'
                  AND scope_id IS NOT DISTINCT FROM CAST(:tenant_id AS uuid)
                  AND key_template = :key_template
                ORDER BY created_at DESC
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "key_template": key_template},
        )
        row = result.mappings().first()
        if row is not None:
            return cast(Mapping[str, Any], row)

        inserted = await self.session.execute(
            text(
                """
                INSERT INTO sys_rate_limit_policy (
                    tenant_id,
                    scope_type,
                    scope_id,
                    key_template,
                    limit_value,
                    window_seconds,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    'tenant',
                    CAST(:tenant_id AS uuid),
                    :key_template,
                    1000,
                    60,
                    '{"source": "mock"}'::jsonb
                )
                RETURNING id::text AS id, key_template, limit_value, window_seconds
                """
            ),
            {**self.tenant_bindings, "key_template": key_template},
        )
        row = inserted.mappings().first()
        if row is None:
            raise ValueError("rate limit policy insert did not return row")
        return cast(Mapping[str, Any], row)

    async def _write_usage(
        self,
        *,
        metric: str,
        amount: int,
        actor_user_id: str,
    ) -> UsageWriteSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO sys_usage_meter (
                    tenant_id,
                    scope_type,
                    scope_id,
                    metric,
                    amount,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    'tenant',
                    CAST(:tenant_id AS uuid),
                    :metric,
                    :amount,
                    CAST(:metadata AS jsonb)
                )
                RETURNING id::text AS id, metric, amount
                """
            ),
            {
                **self.tenant_bindings,
                "metric": metric,
                "amount": amount,
                "metadata": json.dumps({"source": "mock", "actor_user_id": actor_user_id}),
            },
        )
        row = result.mappings().first()
        if row is None:
            raise ValueError("usage insert did not return row")
        return UsageWriteSummary(**row)

    async def _check_quota(self, policy: Mapping[str, Any]) -> QuotaCheck:
        result = await self.session.execute(
            text(
                """
                SELECT COALESCE(SUM(amount), 0)::bigint
                FROM sys_usage_meter
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND scope_type = 'tenant'
                  AND scope_id IS NOT DISTINCT FROM CAST(:tenant_id AS uuid)
                  AND metric = :metric
                  AND occurred_at >= date_trunc('day', now())
                """
            ),
            {**self.tenant_bindings, "metric": MOCK_TOKEN_METRIC},
        )
        used = int(result.scalar_one_or_none() or 0)
        limit_value = int(policy["limit_value"])
        return QuotaCheck(
            policy_id=str(policy["id"]),
            metric=str(policy["metric"]),
            period=str(policy["period"]),
            limit_value=limit_value,
            used=used,
            remaining=max(limit_value - used, 0),
            allowed=used <= limit_value,
        )

    async def _check_rate_limit(self, policy: Mapping[str, Any]) -> RateLimitCheck:
        result = await self.session.execute(
            text(
                """
                SELECT COALESCE(SUM(amount), 0)::bigint
                FROM sys_usage_meter
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND scope_type = 'tenant'
                  AND scope_id IS NOT DISTINCT FROM CAST(:tenant_id AS uuid)
                  AND metric = :metric
                  AND occurred_at >= now() - (:window_seconds * interval '1 second')
                """
            ),
            {
                **self.tenant_bindings,
                "metric": MOCK_REQUEST_METRIC,
                "window_seconds": int(policy["window_seconds"]),
            },
        )
        used = int(result.scalar_one_or_none() or 0)
        limit_value = int(policy["limit_value"])
        return RateLimitCheck(
            policy_id=str(policy["id"]),
            key_template=str(policy["key_template"]),
            limit_value=limit_value,
            window_seconds=int(policy["window_seconds"]),
            used_in_window=used,
            remaining=max(limit_value - used, 0),
            allowed=used <= limit_value,
        )


def _resolved_profile_from_row(row: Mapping[str, Any]) -> ResolvedModelProfile:
    return ResolvedModelProfile(
        profile=ModelProfileRef(
            provider_type=str(row["provider_type"]),
            deployment_id=str(row["deployment_id"]),
            model_profile_id=str(row["model_profile_id"]),
            model_name=str(row["model_name"]),
        ),
        model_kind=str(row["model_kind"]),
        cost_spec=json_object(row.get("cost_spec")),
    )
