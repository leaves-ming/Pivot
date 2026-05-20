from __future__ import annotations

from typing import Optional

from pivot import __version__
from pivot.domain.production import (
    AgentWorkerRuntimeStatus,
    DatabaseReadiness,
    HealthResponse,
    PerformanceMetricRow,
    ProductionCheck,
    ProductionConfigExport,
    ProductionReadinessReport,
    QueueRuntimeStatus,
    ReadinessComponent,
    SystemReadiness,
)
from pivot.infrastructure.repositories.production import ProductionRepository
from pivot.infrastructure.schema import SchemaReadiness
from pivot.settings import Settings
from pivot.workers.agent import agent_worker_metric_snapshot
from pivot.workers.eval import eval_worker_metric_snapshot

SERVICE_NAME = "pivot-backend"


def health_response(settings: Settings, database: DatabaseReadiness) -> HealthResponse:
    database_status = "configured" if settings.database_configured else "not_configured"
    if database.status == "ready":
        database_status = "ready"
    elif database.status == "failed":
        database_status = "failed"
    return HealthResponse(
        status="ok",
        service=SERVICE_NAME,
        version=__version__,
        env=settings.env,
        database=database_status,
    )


def system_readiness(
    settings: Settings,
    database: DatabaseReadiness,
    schema: SchemaReadiness,
) -> SystemReadiness:
    components = [
        ReadinessComponent(name="database", status=database.status, detail=database.detail),
        ReadinessComponent(
            name="schema",
            status=schema.status,
            detail=schema.detail,
            metadata={
                "checked_table_count": len(schema.checked_tables),
                "missing_tables": schema.missing_tables,
            },
        ),
        ReadinessComponent(
            name="worker",
            status="enabled" if _any_worker_enabled(settings) else "disabled",
            detail=f"queue={settings.queue_backend} batch_size={settings.worker_batch_size}",
            optional=True,
        ),
        _agent_worker_runtime_component(settings),
        _eval_worker_runtime_component(settings),
        ReadinessComponent(
            name="provider",
            status="configured",
            detail=f"timeout_seconds={settings.provider_timeout_seconds}",
            optional=True,
        ),
        ReadinessComponent(
            name="rabbitmq",
            status=_rabbitmq_status(settings),
            detail="configured" if settings.rabbitmq_configured else "PIVOT_RABBITMQ_URL not set",
            optional=True,
        ),
        ReadinessComponent(
            name="otel",
            status="configured" if settings.otel_configured else "not_configured",
            detail="PIVOT_OTEL_ENDPOINT configured"
            if settings.otel_configured
            else "OpenTelemetry exporter is not configured",
            optional=True,
        ),
    ]
    status = "ready"
    if database.status == "failed" or schema.status in {"blocked", "failed"}:
        status = "blocked"
    elif any(component.status in {"not_configured", "disabled"} for component in components):
        status = "degraded"
    return SystemReadiness(
        status=status,
        service=SERVICE_NAME,
        version=__version__,
        environment=settings.env,
        components=components,
        database=database.status,
        worker="enabled" if _any_worker_enabled(settings) else "disabled",
        provider="configured",
        rabbitmq=_rabbitmq_status(settings),
        otel="configured" if settings.otel_configured else "not_configured",
        metrics_enabled=settings.metrics_enabled,
    )


async def production_readiness_report(
    settings: Settings,
    database: DatabaseReadiness,
    schema: SchemaReadiness,
    repository: Optional[ProductionRepository] = None,
) -> ProductionReadinessReport:
    checks = _config_checks(settings)
    checks.append(
        ProductionCheck(
            name="database_ready",
            status="passed" if database.status in {"ready", "not_configured"} else "failed",
            severity="critical",
            detail=database.detail,
        )
    )
    checks.append(
        ProductionCheck(
            name="schema_ready",
            status="passed" if schema.status in {"ready", "not_configured"} else "failed",
            severity="critical",
            detail=schema.detail,
        )
    )
    read_model = await _production_read_model(repository)
    if repository is not None:
        checks.extend(await _repository_readiness_checks(repository, read_model))
    status = _report_status(checks)
    return ProductionReadinessReport(
        status=status,
        environment=settings.env,
        checks=checks,
        security_policies=read_model.security_policies,
        observability_rules=read_model.observability_rules,
        backup_policies=read_model.backup_policies,
        restore_drills=read_model.restore_drills,
        soak_runs=read_model.soak_runs,
        model_circuit_breakers=read_model.model_circuit_breakers,
        model_ops_alerts=read_model.model_ops_alerts,
        alert_deliveries=read_model.alert_deliveries,
        rollout_policies=read_model.rollout_policies,
        retention_policies=read_model.retention_policies,
        deployment_profiles=read_model.deployment_profiles,
        performance_baselines=read_model.performance_baselines,
    )


def production_config_export(
    settings: Settings,
    readiness: ProductionReadinessReport,
) -> ProductionConfigExport:
    return ProductionConfigExport(
        env=settings.env,
        http_addr=settings.public_http_addr,
        metrics_enabled=settings.metrics_enabled,
        otel_configured=settings.otel_configured,
        secret_manager=settings.secret_manager,
        external_allow_list=settings.external_allow_list,
        public_link_default_ttl_seconds=settings.public_link_default_ttl_seconds,
        object_store_backend=settings.object_store_backend,
        queue_backend=settings.queue_backend,
        rabbitmq_configured=settings.rabbitmq_configured,
        queue_runtime=queue_runtime_status(settings),
        queue_batch_size=settings.worker_batch_size,
        agent_worker_enabled=settings.agent_worker_enabled,
        agent_worker_runtime=agent_worker_runtime_status(settings),
        eval_worker_enabled=settings.eval_worker_enabled,
        parser_worker_enabled=settings.parser_worker_enabled,
        parser_max_workers=settings.parser_max_workers,
        provider_lease_timeout_seconds=settings.provider_lease_timeout_seconds,
        parser_sandbox_enabled=settings.parser_sandbox_enabled,
        parser_sandbox_network=settings.parser_sandbox_network,
        backup_dir=settings.backup_dir,
        private_model_required=settings.private_model_required,
        readiness_status=readiness.status,
        security_policies=readiness.security_policies,
        observability_rules=readiness.observability_rules,
        backup_policies=readiness.backup_policies,
        model_circuit_breakers=readiness.model_circuit_breakers,
        model_ops_alerts=readiness.model_ops_alerts,
        alert_deliveries=readiness.alert_deliveries,
        rollout_policies=readiness.rollout_policies,
        retention_policies=readiness.retention_policies,
        deployment_profiles=readiness.deployment_profiles,
    )


async def metrics_text(
    settings: Settings,
    tenant_id: Optional[str],
    repository: Optional[ProductionRepository] = None,
) -> str:
    tenant_filter = tenant_id or "00000000-0000-0000-0000-000000000101"
    escaped_tenant = _prometheus_label_value(tenant_filter)
    if repository is None:
        return _static_metrics_text(settings, escaped_tenant)

    metrics = await repository.metrics_snapshot()
    performance_lines = _performance_metric_lines(
        tenant_filter,
        await repository.performance_metric_rows(),
    )
    lines = [
        "# HELP pivot_python_backend_info Python backend build info",
        "# TYPE pivot_python_backend_info gauge",
        (
            'pivot_python_backend_info{service="pivot-backend",'
            f'version="{__version__}",env="{settings.env}"}} 1'
        ),
        "# HELP pivot_ai_runs_total AI runs by tenant",
        "# TYPE pivot_ai_runs_total gauge",
        f'pivot_ai_runs_total{{tenant_id="{escaped_tenant}"}} {metrics.run_count}',
        "# HELP pivot_ai_runs_failed_total Failed AI runs by tenant",
        "# TYPE pivot_ai_runs_failed_total gauge",
        f'pivot_ai_runs_failed_total{{tenant_id="{escaped_tenant}"}} {metrics.failed_runs}',
        "# HELP pivot_ai_runs_error_rate Failed AI run rate by tenant",
        "# TYPE pivot_ai_runs_error_rate gauge",
        f'pivot_ai_runs_error_rate{{tenant_id="{escaped_tenant}"}} {metrics.run_error_rate}',
        "# HELP pivot_tool_calls_total Tool calls by tenant",
        "# TYPE pivot_tool_calls_total gauge",
        f'pivot_tool_calls_total{{tenant_id="{escaped_tenant}"}} {metrics.tool_calls}',
        "# HELP pivot_eval_runs_total Eval runs by tenant",
        "# TYPE pivot_eval_runs_total gauge",
        f'pivot_eval_runs_total{{tenant_id="{escaped_tenant}"}} {metrics.eval_runs}',
        "# HELP pivot_jobs_queued_total Queued scheduler jobs by tenant",
        "# TYPE pivot_jobs_queued_total gauge",
        f'pivot_jobs_queued_total{{tenant_id="{escaped_tenant}"}} {metrics.queued_jobs}',
        "# HELP pivot_parser_jobs_active_total Active parser jobs by tenant",
        "# TYPE pivot_parser_jobs_active_total gauge",
        f'pivot_parser_jobs_active_total{{tenant_id="{escaped_tenant}"}} {metrics.parser_jobs}',
        "# HELP pivot_model_usage_total Model usage rows by tenant",
        "# TYPE pivot_model_usage_total gauge",
        f'pivot_model_usage_total{{tenant_id="{escaped_tenant}"}} {metrics.model_usage}',
        "# HELP pivot_model_cost_daily_usd Estimated model cost in the last 24 hours by tenant",
        "# TYPE pivot_model_cost_daily_usd gauge",
        f'pivot_model_cost_daily_usd{{tenant_id="{escaped_tenant}"}} {metrics.model_cost_daily}',
        "# HELP pivot_model_routes_active_total Active model routes by tenant",
        "# TYPE pivot_model_routes_active_total gauge",
        (
            "pivot_model_routes_active_total"
            f'{{tenant_id="{escaped_tenant}"}} {metrics.active_model_routes}'
        ),
        (
            "# HELP pivot_model_route_circuit_breakers_open_total "
            "Open model route circuit breakers by tenant"
        ),
        "# TYPE pivot_model_route_circuit_breakers_open_total gauge",
        (
            "pivot_model_route_circuit_breakers_open_total"
            f'{{tenant_id="{escaped_tenant}"}} {metrics.open_model_breakers}'
        ),
        "# HELP pivot_model_ops_alerts_open_total Open model ops alerts by tenant",
        "# TYPE pivot_model_ops_alerts_open_total gauge",
        (
            "pivot_model_ops_alerts_open_total"
            f'{{tenant_id="{escaped_tenant}"}} {metrics.open_model_alerts}'
        ),
        (
            "# HELP pivot_model_ops_alerts_critical_open_total "
            "Open critical model ops alerts by tenant"
        ),
        "# TYPE pivot_model_ops_alerts_critical_open_total gauge",
        (
            "pivot_model_ops_alerts_critical_open_total"
            f'{{tenant_id="{escaped_tenant}"}} {metrics.critical_model_alerts}'
        ),
        "# HELP pivot_alert_deliveries_failed_total Failed alert deliveries by tenant",
        "# TYPE pivot_alert_deliveries_failed_total gauge",
        (
            "pivot_alert_deliveries_failed_total"
            f'{{tenant_id="{escaped_tenant}"}} {metrics.failed_alert_deliveries}'
        ),
        "# HELP pivot_rollout_policies_active_total Active rollout policies by tenant",
        "# TYPE pivot_rollout_policies_active_total gauge",
        (
            "pivot_rollout_policies_active_total"
            f'{{tenant_id="{escaped_tenant}"}} {metrics.active_rollouts}'
        ),
        "# HELP pivot_rollout_policies_paused_total Paused rollout policies by tenant",
        "# TYPE pivot_rollout_policies_paused_total gauge",
        (
            "pivot_rollout_policies_paused_total"
            f'{{tenant_id="{escaped_tenant}"}} {metrics.paused_rollouts}'
        ),
    ]
    lines.extend(_agent_worker_metric_lines(settings))
    lines.extend(_eval_worker_metric_lines(settings))
    return "\n".join(lines) + "\n" + performance_lines


def _static_metrics_text(settings: Settings, escaped_tenant: str) -> str:
    lines = [
        "# HELP pivot_python_backend_info Python backend build info",
        "# TYPE pivot_python_backend_info gauge",
        (
            'pivot_python_backend_info{service="pivot-backend",'
            f'version="{__version__}",env="{settings.env}"}} 1'
        ),
        "# HELP pivot_ai_runs_total AI runs by tenant",
        "# TYPE pivot_ai_runs_total gauge",
        f'pivot_ai_runs_total{{tenant_id="{escaped_tenant}"}} 0',
        "# HELP pivot_jobs_queued_total Queued scheduler jobs by tenant",
        "# TYPE pivot_jobs_queued_total gauge",
        f'pivot_jobs_queued_total{{tenant_id="{escaped_tenant}"}} 0',
        "# HELP pivot_model_usage_total Model usage rows by tenant",
        "# TYPE pivot_model_usage_total gauge",
        f'pivot_model_usage_total{{tenant_id="{escaped_tenant}"}} 0',
        *_agent_worker_metric_lines(settings),
        *_eval_worker_metric_lines(settings),
    ]
    return "\n".join(lines) + "\n"


def _performance_metric_lines(tenant_id: str, rows: list[PerformanceMetricRow]) -> str:
    escaped_tenant = _prometheus_label_value(tenant_id)
    lines = [
        "# HELP pivot_performance_baseline_target_p95_ms Target p95 latency by scenario",
        "# TYPE pivot_performance_baseline_target_p95_ms gauge",
        "# HELP pivot_performance_baseline_last_p95_ms Last measured p95 latency by scenario",
        "# TYPE pivot_performance_baseline_last_p95_ms gauge",
    ]
    for row in rows:
        escaped_scenario = _prometheus_label_value(row.scenario)
        lines.append(
            "pivot_performance_baseline_target_p95_ms"
            f'{{tenant_id="{escaped_tenant}",scenario="{escaped_scenario}"}} {row.target_p95_ms}'
        )
        if row.last_p95_ms is not None:
            lines.append(
                "pivot_performance_baseline_last_p95_ms"
                f'{{tenant_id="{escaped_tenant}",scenario="{escaped_scenario}"}} {row.last_p95_ms}'
            )
    return "\n".join(lines) + "\n"


def _prometheus_label_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


async def _production_read_model(
    repository: Optional[ProductionRepository],
) -> ProductionReadinessReport:
    if repository is None:
        return ProductionReadinessReport(
            status="ready",
            environment="",
            checks=[],
            security_policies=[],
            observability_rules=[],
            backup_policies=[],
            restore_drills=[],
            soak_runs=[],
            model_circuit_breakers=[],
            model_ops_alerts=[],
            alert_deliveries=[],
            rollout_policies=[],
            retention_policies=[],
            deployment_profiles=[],
            performance_baselines=[],
        )
    return ProductionReadinessReport(
        status="ready",
        environment="",
        checks=[],
        security_policies=await repository.security_policies(),
        observability_rules=await repository.observability_rules(),
        backup_policies=await repository.backup_policies(),
        restore_drills=await repository.restore_drills(),
        soak_runs=await repository.soak_runs(),
        model_circuit_breakers=await repository.model_circuit_breakers(),
        model_ops_alerts=await repository.model_ops_alerts(),
        alert_deliveries=await repository.alert_deliveries(),
        rollout_policies=await repository.rollout_policies(),
        retention_policies=await repository.retention_policies(),
        deployment_profiles=await repository.deployment_profiles(),
        performance_baselines=await repository.performance_baselines(),
    )


def queue_runtime_status(settings: Settings) -> QueueRuntimeStatus:
    rabbitmq_selected = settings.queue_backend == "rabbitmq"
    return QueueRuntimeStatus(
        backend=settings.queue_backend,
        batch_size=settings.worker_batch_size,
        postgres_agent_worker_supported=settings.queue_backend == "postgres",
        rabbitmq_selected=rabbitmq_selected,
        rabbitmq_configured=settings.rabbitmq_configured,
        rabbitmq_adapter_status=_rabbitmq_status(settings),
    )


def agent_worker_runtime_status(settings: Settings) -> AgentWorkerRuntimeStatus:
    if not settings.agent_worker_enabled:
        status = "disabled"
    elif settings.queue_backend == "postgres":
        status = "ready"
    elif settings.queue_backend == "rabbitmq" and settings.rabbitmq_configured:
        status = "adapter_pending"
    else:
        status = "blocked"
    return AgentWorkerRuntimeStatus(
        enabled=settings.agent_worker_enabled,
        queue="ai_agent_run_queue",
        backend=settings.queue_backend,
        batch_size=settings.worker_batch_size,
        lease_timeout_seconds=settings.provider_lease_timeout_seconds,
        status=status,
    )


def _agent_worker_runtime_component(settings: Settings) -> ReadinessComponent:
    runtime = agent_worker_runtime_status(settings)
    snapshot = agent_worker_metric_snapshot()
    return ReadinessComponent(
        name="agent_worker_runtime",
        status=runtime.status,
        detail=(
            f"queue={runtime.queue} backend={runtime.backend} "
            f"batch_size={runtime.batch_size} poll_interval_seconds="
            f"{settings.agent_worker_poll_interval_seconds}"
        ),
        optional=True,
        metadata={
            "enabled": runtime.enabled,
            "iterations_total": snapshot.iterations_total,
            "claimed_total": snapshot.claimed_total,
            "completed_total": snapshot.completed_total,
            "failed_total": snapshot.failed_total,
            "recovered_total": snapshot.recovered_total,
            "skipped_total": snapshot.skipped_total,
            "last_run_status": snapshot.last_run_status,
        },
    )


def _eval_worker_runtime_component(settings: Settings) -> ReadinessComponent:
    snapshot = eval_worker_metric_snapshot()
    if not settings.eval_worker_enabled:
        status = "disabled"
    elif settings.queue_backend == "postgres":
        status = "ready"
    elif settings.queue_backend == "rabbitmq" and settings.rabbitmq_configured:
        status = "adapter_pending"
    else:
        status = "blocked"
    return ReadinessComponent(
        name="eval_worker_runtime",
        status=status,
        detail=(
            f"queue=eval backend={settings.queue_backend} "
            f"batch_size={settings.worker_batch_size} poll_interval_seconds="
            f"{settings.agent_worker_poll_interval_seconds}"
        ),
        optional=True,
        metadata={
            "enabled": settings.eval_worker_enabled,
            "iterations_total": snapshot.iterations_total,
            "claimed_total": snapshot.claimed_total,
            "completed_total": snapshot.completed_total,
            "failed_total": snapshot.failed_total,
            "skipped_total": snapshot.skipped_total,
            "last_run_status": snapshot.last_run_status,
        },
    )


def _agent_worker_metric_lines(settings: Settings) -> list[str]:
    snapshot = agent_worker_metric_snapshot()
    enabled = 1 if settings.agent_worker_enabled else 0
    escaped_backend = _prometheus_label_value(settings.queue_backend)
    escaped_status = _prometheus_label_value(snapshot.last_run_status)
    labels = f'backend="{escaped_backend}",queue="agent"'
    status_labels = f'{labels},last_run_status="{escaped_status}"'
    return [
        "# HELP pivot_agent_worker_enabled Agent worker enabled flag",
        "# TYPE pivot_agent_worker_enabled gauge",
        f"pivot_agent_worker_enabled{{{labels}}} {enabled}",
        "# HELP pivot_agent_worker_iterations_total Agent worker iterations in this process",
        "# TYPE pivot_agent_worker_iterations_total counter",
        f"pivot_agent_worker_iterations_total{{{status_labels}}} {snapshot.iterations_total}",
        "# HELP pivot_agent_worker_claimed_total Agent queue runs claimed in this process",
        "# TYPE pivot_agent_worker_claimed_total counter",
        f"pivot_agent_worker_claimed_total{{{labels}}} {snapshot.claimed_total}",
        "# HELP pivot_agent_worker_completed_total Agent queue runs completed in this process",
        "# TYPE pivot_agent_worker_completed_total counter",
        f"pivot_agent_worker_completed_total{{{labels}}} {snapshot.completed_total}",
        "# HELP pivot_agent_worker_failed_total Agent queue runs failed in this process",
        "# TYPE pivot_agent_worker_failed_total counter",
        f"pivot_agent_worker_failed_total{{{labels}}} {snapshot.failed_total}",
        "# HELP pivot_agent_worker_recovered_total Agent queue leases recovered in this process",
        "# TYPE pivot_agent_worker_recovered_total counter",
        f"pivot_agent_worker_recovered_total{{{labels}}} {snapshot.recovered_total}",
        "# HELP pivot_agent_worker_skipped_total Agent worker skipped iterations in this process",
        "# TYPE pivot_agent_worker_skipped_total counter",
        f"pivot_agent_worker_skipped_total{{{labels}}} {snapshot.skipped_total}",
    ]


def _eval_worker_metric_lines(settings: Settings) -> list[str]:
    snapshot = eval_worker_metric_snapshot()
    enabled = 1 if settings.eval_worker_enabled else 0
    escaped_backend = _prometheus_label_value(settings.queue_backend)
    escaped_status = _prometheus_label_value(snapshot.last_run_status)
    labels = f'backend="{escaped_backend}",queue="eval"'
    status_labels = f'{labels},last_run_status="{escaped_status}"'
    return [
        "# HELP pivot_eval_worker_enabled Eval worker enabled flag",
        "# TYPE pivot_eval_worker_enabled gauge",
        f"pivot_eval_worker_enabled{{{labels}}} {enabled}",
        "# HELP pivot_eval_worker_iterations_total Eval worker iterations in this process",
        "# TYPE pivot_eval_worker_iterations_total counter",
        f"pivot_eval_worker_iterations_total{{{status_labels}}} {snapshot.iterations_total}",
        "# HELP pivot_eval_worker_claimed_total Eval jobs claimed in this process",
        "# TYPE pivot_eval_worker_claimed_total counter",
        f"pivot_eval_worker_claimed_total{{{labels}}} {snapshot.claimed_total}",
        "# HELP pivot_eval_worker_completed_total Eval jobs completed in this process",
        "# TYPE pivot_eval_worker_completed_total counter",
        f"pivot_eval_worker_completed_total{{{labels}}} {snapshot.completed_total}",
        "# HELP pivot_eval_worker_failed_total Eval jobs failed in this process",
        "# TYPE pivot_eval_worker_failed_total counter",
        f"pivot_eval_worker_failed_total{{{labels}}} {snapshot.failed_total}",
        "# HELP pivot_eval_worker_skipped_total Eval worker skipped iterations in this process",
        "# TYPE pivot_eval_worker_skipped_total counter",
        f"pivot_eval_worker_skipped_total{{{labels}}} {snapshot.skipped_total}",
    ]


def _config_checks(settings: Settings) -> list[ProductionCheck]:
    return [
        _boolean_check(
            "metrics_enabled",
            settings.metrics_enabled,
            "critical",
            "PIVOT_METRICS_ENABLED should stay enabled in production",
        ),
        _boolean_check(
            "otel_endpoint_configured",
            settings.otel_configured or settings.env != "production",
            "critical" if settings.env == "production" else "warning",
            "PIVOT_OTEL_ENDPOINT should be set in production",
        ),
        _boolean_check(
            "secret_manager_configured",
            bool(settings.secret_manager.strip()),
            "critical",
            "PIVOT_SECRET_MANAGER must select local_aes_gcm, vault, or kms",
        ),
        _boolean_check(
            "kms_or_vault_for_production",
            settings.env != "production" or settings.secret_manager in {"vault", "kms"},
            "critical",
            "production must use vault or kms secret manager",
        ),
        _boolean_check(
            "secret_key_not_placeholder_in_production",
            settings.env != "production"
            or settings.secret_key_base64 != "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
            "critical",
            "production must not use the deterministic local secret key",
        ),
        _boolean_check(
            "external_allow_list_configured",
            bool(settings.external_allow_list),
            "critical",
            "PIVOT_EXTERNAL_ALLOW_LIST must be explicit",
        ),
        _boolean_check(
            "public_link_ttl_capped",
            settings.public_link_default_ttl_seconds <= 86400,
            "critical",
            "public link default TTL must be <= 86400 seconds",
        ),
        _boolean_check(
            "queue_batch_size_configured",
            1 <= settings.worker_batch_size <= 1000,
            "warning",
            "PIVOT_QUEUE_BATCH_SIZE must be between 1 and 1000",
        ),
        _boolean_check(
            "provider_lease_timeout_configured",
            30 <= settings.provider_lease_timeout_seconds <= 3600,
            "warning",
            "PIVOT_PROVIDER_LEASE_TIMEOUT_SECONDS should be between 30 and 3600",
        ),
        _boolean_check(
            "parser_sandbox_enabled",
            settings.parser_sandbox_enabled
            and settings.parser_sandbox_network == "disabled"
            and settings.parser_sandbox_timeout_seconds <= 300,
            "critical",
            "parser sandbox must disable network and cap execution time",
        ),
        _boolean_check(
            "parser_workers_configured",
            not settings.parser_worker_enabled or settings.parser_max_workers >= 1,
            "warning",
            "enabled parser worker requires at least one configured worker",
        ),
        _boolean_check(
            "rabbitmq_backend_configured_when_selected",
            settings.queue_backend != "rabbitmq" or settings.rabbitmq_configured,
            "critical",
            "PIVOT_RABBITMQ_URL is required when PIVOT_QUEUE_BACKEND=rabbitmq",
        ),
        _boolean_check(
            "agent_worker_uses_supported_queue_backend",
            not settings.agent_worker_enabled
            or _queue_backend_supports_local_agent_worker(settings),
            "warning",
            (
                "local agent worker currently supports PIVOT_QUEUE_BACKEND=postgres; "
                "RabbitMQ remains an optional adapter boundary"
            ),
        ),
        _boolean_check(
            "private_model_no_public_fallback",
            not settings.private_model_required or not settings.external_allow_list,
            "critical",
            "private model deployments must not keep public egress fallback allow-list enabled",
        ),
    ]


async def _repository_readiness_checks(
    repository: ProductionRepository,
    read_model: ProductionReadinessReport,
) -> list[ProductionCheck]:
    counters = await repository.readiness_counters()
    checks = [
        _count_check(
            "security_policies",
            sum(1 for policy in read_model.security_policies if policy.get("enabled")),
            10,
            "critical",
        ),
        _count_check(
            "observability_rules",
            sum(1 for rule in read_model.observability_rules if rule.get("enabled")),
            7,
            "critical",
        ),
        _count_check(
            "backup_policies",
            sum(1 for policy in read_model.backup_policies if policy.get("status") == "configured"),
            2,
            "critical",
        ),
        _count_check("restore_drills", len(read_model.restore_drills), 2, "warning"),
        _boolean_check(
            "one_week_soak_run_recorded",
            any(
                run.get("status") == "passed"
                and int(run.get("observed_duration_seconds") or 0)
                >= int(run.get("required_duration_seconds") or 0)
                for run in read_model.soak_runs
            ),
            "warning",
            "requires a passed ai_production_soak_run with observed duration >= 604800 seconds",
        ),
        _boolean_check(
            "model_route_circuit_breaker_coverage",
            counters.active_model_routes == 0
            or counters.model_circuit_breaker_count >= counters.active_model_routes,
            "warning",
            (
                f"{counters.model_circuit_breaker_count}/{counters.active_model_routes} "
                "active model routes have circuit breakers"
            ),
        ),
        _zero_check(
            "model_route_circuit_breakers_open",
            counters.open_model_circuit_breakers,
            "warning",
            "open model route circuit breakers",
        ),
        _zero_check(
            "critical_model_ops_alerts_open",
            counters.open_critical_model_ops_alerts,
            "critical",
            "open critical model ops alerts",
        ),
        _zero_check(
            "alert_deliveries_failed",
            counters.failed_alert_deliveries,
            "warning",
            "failed alert deliveries",
        ),
        _zero_check(
            "alert_deliveries_retry_overdue",
            counters.overdue_alert_deliveries,
            "warning",
            "overdue alert deliveries",
        ),
        _count_check("rollout_policies", len(read_model.rollout_policies), 1, "warning"),
        _zero_check(
            "rollouts_paused",
            counters.paused_rollouts,
            "warning",
            "paused rollout policies",
        ),
        _zero_check(
            "rollouts_requiring_rollback",
            counters.rollback_required_rollouts,
            "critical",
            "rollout policies requiring rollback",
        ),
        _count_check(
            "retention_policies",
            sum(1 for policy in read_model.retention_policies if policy.get("enabled")),
            6,
            "critical",
        ),
        _count_check("deployment_profiles", len(read_model.deployment_profiles), 3, "warning"),
        _count_check("performance_baselines", len(read_model.performance_baselines), 8, "warning"),
    ]
    checks.extend(await _database_policy_checks(repository))
    return checks


async def _database_policy_checks(repository: ProductionRepository) -> list[ProductionCheck]:
    counts = await repository.policy_violation_counts()
    return [
        _zero_check(
            "public_links_have_ttl",
            counts.public_links_without_expiry,
            "critical",
            "active public links without expires_at",
        ),
        _zero_check(
            "api_keys_have_scope_and_expiry",
            counts.api_keys_without_scope,
            "critical",
            "active API keys without scopes or expiry",
        ),
        _zero_check(
            "high_risk_tools_require_approval",
            counts.high_risk_without_manual_approval,
            "critical",
            "high-risk tools with auto approval",
        ),
        _zero_check(
            "public_model_endpoint_requires_approval",
            counts.public_model_without_approval,
            "critical",
            "public model routes without explicit egress approval",
        ),
        _zero_check(
            "private_model_routes_do_not_public_fallback",
            counts.private_route_with_public_fallback,
            "critical",
            "private or dedicated model routes with public fallback",
        ),
        _zero_check(
            "webhooks_have_signature_secret",
            counts.webhooks_without_secret,
            "critical",
            "enabled webhooks without signature secret",
        ),
    ]


def _count_check(name: str, actual: int, expected: int, severity: str) -> ProductionCheck:
    return _boolean_check(
        name,
        actual >= expected,
        severity,
        f"found {actual}/{expected} expected records",
    )


def _zero_check(name: str, actual: int, severity: str, label: str) -> ProductionCheck:
    return _boolean_check(name, actual == 0, severity, f"{actual} {label}")


def _boolean_check(name: str, condition: bool, severity: str, detail: str) -> ProductionCheck:
    return ProductionCheck(
        name=name,
        status="passed" if condition else "failed",
        severity=severity,
        detail=detail,
    )


def _report_status(checks: list[ProductionCheck]) -> str:
    if any(check.status == "failed" and check.severity == "critical" for check in checks):
        return "blocked"
    if any(check.status == "failed" for check in checks):
        return "warning"
    return "ready"


def _any_worker_enabled(settings: Settings) -> bool:
    return (
        settings.agent_worker_enabled
        or settings.eval_worker_enabled
        or settings.parser_worker_enabled
    )


def _queue_backend_supports_local_agent_worker(settings: Settings) -> bool:
    return settings.queue_backend == "postgres"


def _rabbitmq_status(settings: Settings) -> str:
    if settings.queue_backend == "rabbitmq" and settings.rabbitmq_configured:
        return "configured"
    if settings.queue_backend == "rabbitmq":
        return "not_configured"
    return "optional"
