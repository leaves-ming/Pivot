from __future__ import annotations

from pathlib import Path

from pivot.infrastructure.schema import CORE_SCHEMA_TABLES, CORE_SCHEMA_TABLES_BY_DOMAIN

REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_BASELINE_DOC = REPO_ROOT / "docs" / "PYTHON_BACKEND_SCHEMA_BASELINE.md"


def test_core_schema_domains_cover_python_migration_required_areas() -> None:
    assert set(CORE_SCHEMA_TABLES_BY_DOMAIN) == {
        "tenant",
        "identity",
        "knowledge",
        "training",
        "agent",
        "eval",
        "delivery",
        "production",
        "trace",
        "queue",
        "outbox",
    }


def test_core_schema_table_list_is_sorted_and_unique() -> None:
    assert CORE_SCHEMA_TABLES == sorted(set(CORE_SCHEMA_TABLES))
    assert "sys_tenant" in CORE_SCHEMA_TABLES
    assert "ai_agent_run_queue" in CORE_SCHEMA_TABLES
    assert "ai_agent_queue_outbox" in CORE_SCHEMA_TABLES


def test_schema_baseline_doc_covers_migrations_and_core_tables() -> None:
    doc = SCHEMA_BASELINE_DOC.read_text(encoding="utf-8")
    migration_files = sorted(
        path.name for path in (REPO_ROOT / "migrations").glob("*.sql") if path.is_file()
    )

    for migration_file in migration_files:
        assert migration_file in doc

    for table in CORE_SCHEMA_TABLES:
        assert table in doc

    for required_index in {
        "idx_sys_resource_permission_lookup",
        "idx_ai_run_tenant_status_time",
        "idx_ai_agent_run_queue_claim",
        "idx_ai_provider_call_lease_active",
        "idx_ai_trace_bundle_tenant_captured",
    }:
        assert required_index in doc

    for state_value in {"waiting_approval", "requeue_requested", "half_open"}:
        assert state_value in doc
