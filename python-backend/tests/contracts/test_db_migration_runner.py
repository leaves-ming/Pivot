from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_db_migrate() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "pivot_db_migrate_test",
        REPO_ROOT / "scripts" / "db_migrate.py",
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["pivot_db_migrate_test"] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop("pivot_db_migrate_test", None)
    return module


def test_db_migration_runner_loads_numbered_root_migrations(tmp_path: Path) -> None:
    module = _load_db_migrate()
    first = tmp_path / "0001_system_control_plane.sql"
    second = tmp_path / "0002_ai_model_and_run.sql"
    second.write_text("select 2;\n", encoding="utf-8")
    first.write_text("select 1;\n", encoding="utf-8")

    migrations = module.load_migrations(tmp_path)

    assert [migration.version for migration in migrations] == [1, 2]
    assert [migration.description for migration in migrations] == [
        "system_control_plane",
        "ai_model_and_run",
    ]
    assert migrations[0].checksum == hashlib.sha256(b"select 1;\n").digest()


def test_db_migration_runner_rejects_bad_migration_filenames(tmp_path: Path) -> None:
    module = _load_db_migrate()
    (tmp_path / "20260101_remote_style.sql").write_text("select 1;\n", encoding="utf-8")

    try:
        module.load_migrations(tmp_path)
    except SystemExit as error:
        assert "bad migration filenames: 20260101_remote_style.sql" in str(error)
    else:  # pragma: no cover
        raise AssertionError("bad migration filename was accepted")


def test_db_migration_runner_database_url_helpers() -> None:
    module = _load_db_migrate()

    assert module.database_name_from_url("postgres://u:p@localhost:55432/pivot") == "pivot"
    assert (
        module.replace_database_name(
            "postgres://u:p@localhost:55432/pivot?sslmode=disable", "postgres"
        )
        == "postgres://u:p@localhost:55432/postgres?sslmode=disable"
    )
    assert module.quote_identifier('pivot"test') == '"pivot""test"'


def test_makefile_and_poc_commands_use_python_migration_runner() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    runbook = (REPO_ROOT / "docs" / "RUNBOOK.md").read_text(encoding="utf-8")
    run_poc = (REPO_ROOT / "scripts" / "run-poc.sh").read_text(encoding="utf-8")
    user_facing_text = makefile + readme + runbook + run_poc

    assert "scripts/db_migrate.py create" in makefile
    assert "scripts/db_migrate.py migrate" in makefile
    assert "make db-create" in run_poc
    assert "make db-migrate" in run_poc
    assert "make db-create" in readme
    assert "make db-migrate" in runbook
    assert "sqlx database create" not in user_facing_text
    assert "sqlx migrate run" not in user_facing_text
