from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.production import (
    PerformanceMetricRow,
    ProductionMetricsSnapshot,
    ProductionPolicyViolationCounts,
    ProductionReadinessCounters,
)
from pivot.infrastructure.repositories.base import Repository


class ProductionRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def readiness_counters(self) -> ProductionReadinessCounters:
        return ProductionReadinessCounters(
            active_model_routes=await self._count(
                """
                SELECT count(*)
                FROM ai_model_route
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND enabled = true
                """
            ),
            model_circuit_breaker_count=await self._count(
                """
                SELECT count(*)
                FROM ai_model_route_circuit_breaker breaker
                JOIN ai_model_route route ON route.id = breaker.model_route_id
                WHERE breaker.tenant_id = CAST(:tenant_id AS uuid)
                  AND route.enabled = true
                """
            ),
            open_model_circuit_breakers=await self._count(
                """
                SELECT count(*)
                FROM ai_model_route_circuit_breaker
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND state = 'open'
                """
            ),
            open_critical_model_ops_alerts=await self._count(
                """
                SELECT count(*)
                FROM ai_model_ops_alert
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND severity = 'critical'
                  AND status IN ('open', 'acknowledged')
                """
            ),
            failed_alert_deliveries=await self._count(
                """
                SELECT count(*)
                FROM ai_alert_delivery
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status = 'failed'
                """
            ),
            overdue_alert_deliveries=await self._count(
                """
                SELECT count(*)
                FROM ai_alert_delivery
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status = 'pending'
                  AND next_retry_at IS NOT NULL
                  AND next_retry_at < now()
                """
            ),
            paused_rollouts=await self._count(
                """
                SELECT count(*)
                FROM ai_rollout_policy
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status = 'paused'
                """
            ),
            rollback_required_rollouts=await self._count(
                """
                SELECT count(*)
                FROM ai_rollout_policy
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status = 'rollback_required'
                """
            ),
        )

    async def policy_violation_counts(self) -> ProductionPolicyViolationCounts:
        return ProductionPolicyViolationCounts(
            public_links_without_expiry=await self._count(
                """
                SELECT count(*)
                FROM ai_public_link
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND revoked_at IS NULL
                  AND expires_at IS NULL
                """
            ),
            api_keys_without_scope=await self._count(
                """
                SELECT count(*)
                FROM ai_api_key
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND revoked_at IS NULL
                  AND (cardinality(scopes) = 0 OR expires_at IS NULL)
                """
            ),
            high_risk_without_manual_approval=await self._count(
                """
                SELECT count(*)
                FROM ai_tool
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND risk_level = 'high'
                  AND approval_policy->>'mode' = 'auto'
                """
            ),
            public_model_without_approval=await self._count(
                """
                SELECT count(*)
                FROM ai_model_route route
                JOIN ai_model_profile profile ON profile.id = route.model_profile_id
                JOIN ai_model_deployment deployment ON deployment.id = profile.deployment_id
                WHERE route.tenant_id = CAST(:tenant_id AS uuid)
                  AND COALESCE(deployment.endpoint_zone, deployment.network_zone) = 'public'
                  AND deployment.egress_allowed = false
                """
            ),
            private_route_with_public_fallback=await self._count(
                """
                SELECT count(*)
                FROM ai_model_route route
                JOIN ai_model_profile profile ON profile.id = route.model_profile_id
                JOIN ai_model_deployment deployment ON deployment.id = profile.deployment_id
                WHERE route.tenant_id = CAST(:tenant_id AS uuid)
                  AND COALESCE(deployment.endpoint_zone, deployment.network_zone)
                      IN ('private', 'dedicated')
                  AND COALESCE((route.policy->>'allow_public_fallback')::boolean, false) = true
                """
            ),
            webhooks_without_secret=await self._count(
                """
                SELECT count(*)
                FROM ai_trigger
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND source_type = 'webhook'
                  AND signature_secret_ref IS NULL
                  AND enabled = true
                """
            ),
        )

    async def metrics_snapshot(self) -> ProductionMetricsSnapshot:
        return ProductionMetricsSnapshot(
            run_count=await self._count(
                "SELECT count(*) FROM ai_run WHERE tenant_id = CAST(:tenant_id AS uuid)"
            ),
            failed_runs=await self._count(
                """
                SELECT count(*)
                FROM ai_run
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status = 'failed'
                """
            ),
            tool_calls=await self._count(
                "SELECT count(*) FROM ai_tool_call WHERE tenant_id = CAST(:tenant_id AS uuid)"
            ),
            eval_runs=await self._count(
                "SELECT count(*) FROM ai_eval_run WHERE tenant_id = CAST(:tenant_id AS uuid)"
            ),
            queued_jobs=await self._count(
                """
                SELECT count(*)
                FROM sys_job
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status = 'queued'
                """
            ),
            parser_jobs=await self._count(
                """
                SELECT count(*)
                FROM ai_parse_job
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status IN ('queued', 'running')
                """
            ),
            model_usage=await self._count(
                "SELECT count(*) FROM ai_model_usage WHERE tenant_id = CAST(:tenant_id AS uuid)"
            ),
            active_model_routes=await self._count(
                """
                SELECT count(*)
                FROM ai_model_route
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND enabled = true
                """
            ),
            open_model_breakers=await self._count(
                """
                SELECT count(*)
                FROM ai_model_route_circuit_breaker
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND state = 'open'
                """
            ),
            open_model_alerts=await self._count(
                """
                SELECT count(*)
                FROM ai_model_ops_alert
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status IN ('open', 'acknowledged')
                """
            ),
            critical_model_alerts=await self._count(
                """
                SELECT count(*)
                FROM ai_model_ops_alert
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND severity = 'critical'
                  AND status IN ('open', 'acknowledged')
                """
            ),
            failed_alert_deliveries=await self._count(
                """
                SELECT count(*)
                FROM ai_alert_delivery
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status = 'failed'
                """
            ),
            active_rollouts=await self._count(
                """
                SELECT count(*)
                FROM ai_rollout_policy
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status = 'active'
                """
            ),
            paused_rollouts=await self._count(
                """
                SELECT count(*)
                FROM ai_rollout_policy
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status = 'paused'
                """
            ),
            run_error_rate=await self._float(
                """
                SELECT
                    CASE
                        WHEN count(*) = 0 THEN 0
                        ELSE count(*) FILTER (WHERE status = 'failed')::float8
                             / count(*)::float8
                    END
                FROM ai_run
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            model_cost_daily=await self._float(
                """
                SELECT COALESCE(sum(estimated_cost), 0)::float8
                FROM ai_model_usage
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND occurred_at >= now() - interval '24 hours'
                """
            ),
        )

    async def security_policies(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT policy_type, name, enabled, config
            FROM ai_security_policy
            WHERE tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY policy_type ASC
            """
        )

    async def observability_rules(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT metric_name, severity, threshold, window_seconds, enabled, runbook_url
            FROM ai_observability_rule
            WHERE tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY metric_name ASC, severity ASC
            """
        )

    async def backup_policies(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT
                target,
                schedule_cron,
                retention_days,
                storage_uri,
                encryption_required,
                last_backup_at::text AS last_backup_at,
                status
            FROM ai_backup_policy
            WHERE tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY target ASC
            """
        )

    async def restore_drills(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT target, status, started_at::text AS started_at,
                   finished_at::text AS finished_at, report
            FROM ai_restore_drill
            WHERE tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY started_at DESC
            LIMIT 20
            """
        )

    async def soak_runs(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT
                status,
                started_at::text AS started_at,
                finished_at::text AS finished_at,
                required_duration_seconds,
                observed_duration_seconds,
                report
            FROM ai_production_soak_run
            WHERE tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY started_at DESC
            LIMIT 20
            """
        )

    async def model_circuit_breakers(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT
                route.id::text AS route_id,
                route.task,
                route.model_kind,
                profile.model_name AS model_profile,
                breaker.state,
                breaker.failure_count,
                breaker.success_count,
                breaker.error_rate::text AS error_rate,
                breaker.opened_at::text AS opened_at,
                breaker.half_opened_at::text AS half_opened_at,
                breaker.next_probe_at::text AS next_probe_at,
                breaker.last_failure_at::text AS last_failure_at,
                breaker.last_success_at::text AS last_success_at,
                breaker.reason,
                breaker.config,
                breaker.metrics,
                breaker.updated_at::text AS updated_at
            FROM ai_model_route_circuit_breaker breaker
            JOIN ai_model_route route ON route.id = breaker.model_route_id
            JOIN ai_model_profile profile ON profile.id = route.model_profile_id
            WHERE breaker.tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY
                CASE breaker.state
                    WHEN 'open' THEN 0
                    WHEN 'half_open' THEN 1
                    ELSE 2
                END,
                route.priority ASC,
                route.created_at DESC
            LIMIT 100
            """
        )

    async def model_ops_alerts(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT
                alert.id::text AS id,
                alert.alert_type,
                alert.severity,
                alert.status,
                alert.title,
                alert.summary,
                route.id::text AS route_id,
                route.task,
                route.model_kind,
                profile.model_name AS model_profile,
                alert.signal,
                alert.delivery_policy,
                alert.first_triggered_at::text AS first_triggered_at,
                alert.last_triggered_at::text AS last_triggered_at,
                alert.acknowledged_at::text AS acknowledged_at,
                alert.resolved_at::text AS resolved_at,
                alert.updated_at::text AS updated_at
            FROM ai_model_ops_alert alert
            LEFT JOIN ai_model_route route ON route.id = alert.model_route_id
            LEFT JOIN ai_model_profile profile ON profile.id = alert.model_profile_id
            WHERE alert.tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY
                CASE alert.status
                    WHEN 'open' THEN 0
                    WHEN 'acknowledged' THEN 1
                    WHEN 'suppressed' THEN 2
                    ELSE 3
                END,
                CASE alert.severity
                    WHEN 'critical' THEN 0
                    WHEN 'warning' THEN 1
                    ELSE 2
                END,
                alert.last_triggered_at DESC
            LIMIT 100
            """
        )

    async def alert_deliveries(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT
                delivery.id::text AS id,
                delivery.alert_id::text AS alert_id,
                alert.alert_type,
                delivery.channel,
                delivery.target,
                delivery.status,
                delivery.attempt_count,
                delivery.next_retry_at::text AS next_retry_at,
                delivery.last_attempt_at::text AS last_attempt_at,
                delivery.sent_at::text AS sent_at,
                delivery.error_message,
                delivery.created_at::text AS created_at
            FROM ai_alert_delivery delivery
            JOIN ai_model_ops_alert alert ON alert.id = delivery.alert_id
            WHERE delivery.tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY
                CASE delivery.status
                    WHEN 'failed' THEN 0
                    WHEN 'pending' THEN 1
                    ELSE 2
                END,
                delivery.created_at DESC
            LIMIT 100
            """
        )

    async def rollout_policies(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT
                policy.id::text AS id,
                policy.target_type,
                COALESCE(
                    app.code || ':' || release.version,
                    route.task || ':' || route.model_kind,
                    policy.name
                ) AS target_name,
                policy.status,
                policy.strategy,
                policy.current_percentage::text AS current_percentage,
                policy.target_percentage::text AS target_percentage,
                policy.sticky_key,
                policy.cohort_rules,
                policy.guardrails,
                policy.metrics,
                count(DISTINCT stage.id)::bigint AS stage_count,
                count(DISTINCT event.id)::bigint AS event_count,
                policy.started_at::text AS started_at,
                policy.paused_at::text AS paused_at,
                policy.completed_at::text AS completed_at,
                policy.updated_at::text AS updated_at
            FROM ai_rollout_policy policy
            LEFT JOIN ai_app_release release ON release.id = policy.app_release_id
            LEFT JOIN ai_app app ON app.id = COALESCE(policy.app_id, release.app_id)
            LEFT JOIN ai_model_route route ON route.id = policy.model_route_id
            LEFT JOIN ai_rollout_stage stage ON stage.rollout_policy_id = policy.id
            LEFT JOIN ai_rollout_event event ON event.rollout_policy_id = policy.id
            WHERE policy.tenant_id = CAST(:tenant_id AS uuid)
            GROUP BY
                policy.id,
                app.code,
                release.version,
                route.task,
                route.model_kind
            ORDER BY
                CASE policy.status
                    WHEN 'rollback_required' THEN 0
                    WHEN 'paused' THEN 1
                    WHEN 'active' THEN 2
                    WHEN 'draft' THEN 3
                    ELSE 4
                END,
                policy.updated_at DESC
            LIMIT 100
            """
        )

    async def retention_policies(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT
                resource_type,
                retention_days,
                delete_mode,
                export_supported,
                legal_hold_supported,
                enabled
            FROM ai_data_retention_policy
            WHERE tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY resource_type ASC
            """
        )

    async def deployment_profiles(self) -> list[dict[str, Any]]:
        result = await self.session.execute(
            text(
                """
                SELECT code, name, profile_type, config, documentation_url
                FROM ai_deployment_profile
                ORDER BY code ASC
                """
            )
        )
        return [dict(row) for row in result.mappings().all()]

    async def performance_baselines(self) -> list[dict[str, Any]]:
        return await self._fetch_all(
            """
            SELECT
                scenario,
                target_p95_ms,
                target_error_rate::text AS target_error_rate,
                target_throughput_per_minute,
                last_measured
            FROM ai_performance_baseline
            WHERE tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY scenario ASC
            """
        )

    async def performance_metric_rows(self) -> list[PerformanceMetricRow]:
        rows = await self._fetch_all(
            """
            SELECT
                scenario,
                target_p95_ms,
                NULLIF(last_measured->>'p95_ms', '')::float8 AS last_p95_ms
            FROM ai_performance_baseline
            WHERE tenant_id = CAST(:tenant_id AS uuid)
            ORDER BY scenario ASC
            """
        )
        return [
            PerformanceMetricRow(
                scenario=str(row["scenario"]),
                target_p95_ms=int(row["target_p95_ms"]),
                last_p95_ms=_optional_float(row.get("last_p95_ms")),
            )
            for row in rows
        ]

    async def _fetch_all(self, query: str) -> list[dict[str, Any]]:
        result = await self.session.execute(text(query), self.tenant_bindings)
        rows = [dict(row) for row in result.mappings().all()]
        for row in rows:
            if self.tenant_guard is not None:
                self.tenant_guard.assert_row(row)
        return rows

    async def _count(self, query: str) -> int:
        value = await self._scalar(query)
        return int(value or 0)

    async def _float(self, query: str) -> float:
        value = await self._scalar(query)
        return float(value or 0)

    async def _scalar(self, query: str) -> Any:
        result = await self.session.execute(text(query), self.tenant_bindings)
        return result.scalar_one_or_none()


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)
