from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = ROOT.parent
SRC = ROOT / "src" / "pivot"

SQL_MARKERS = (
    "select ",
    "insert ",
    "update ",
    "delete ",
    " from ",
    " join ",
    "sqlalchemy.text",
    "create_async_engine",
)

APPLICATION_SQL_MARKERS = (
    "sqlalchemy.text",
    "session.execute",
    "create_async_engine",
    "insert into",
    "delete from",
    " from ai_",
    " from sys_",
    " join ai_",
    " join sys_",
)

PROVIDER_LOG_MARKERS = (
    "logging.",
    "getlogger(",
    "logger.",
    "print(",
)

PROVIDER_PAYLOAD_MARKERS = (
    "request.input",
    "prompt",
    "messages",
    "api_key",
    "authorization",
    "secret",
)

SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(
        r"(?i)(?:api[_-]?key|secret|token|password)\s*=\s*['\"]"
        r"(?!changeme|change-me|placeholder|test|local|dummy|mock|example|dev|pivot|ghp_pivot)"
        r"[^'\"]{12,}['\"]"
    ),
)


def test_api_routes_do_not_embed_sql_or_create_database_engines() -> None:
    offenders: list[str] = []
    for path in (SRC / "api" / "routes").glob("*.py"):
        text = path.read_text(encoding="utf-8").lower()
        if any(marker in text for marker in SQL_MARKERS):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_application_layer_does_not_depend_on_fastapi_protocol_types() -> None:
    offenders: list[str] = []
    for path in (SRC / "application").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "fastapi" in text or "starlette" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_application_layer_does_not_embed_sql() -> None:
    offenders: list[str] = []
    for path in (SRC / "application").glob("*.py"):
        text = path.read_text(encoding="utf-8").lower()
        if any(marker in text for marker in APPLICATION_SQL_MARKERS):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_first_repository_batch_is_used_by_application_services() -> None:
    expected = {
        "AuditRepository": "application/audit.py",
        "ConnectorRepository": "application/connectors.py",
        "DeliveryRepository": "application/delivery.py",
        "EvalRepository": "application/eval.py",
        "IdentityRepository": "application/identity.py",
        "KnowledgeRepository": "application/knowledge.py",
        "ModelRepository": "application/model.py",
        "ParserWorkerRepository": "application/parser_worker.py",
        "PermissionRepository": "application/permission.py",
        "ProductionRepository": "application/production.py",
        "RunGraphRepository": "application/run_graph.py",
        "SchedulerRepository": "application/scheduler.py",
        "TenantRepository": "application/tenant.py",
        "ToolingRepository": "application/tooling.py",
        "TrainingRepository": "application/training.py",
    }
    for repository_name, relative_path in expected.items():
        text = (SRC / relative_path).read_text(encoding="utf-8")
        assert repository_name in text


def test_repositories_do_not_depend_on_http_dtos() -> None:
    offenders: list[str] = []
    for path in (SRC / "infrastructure" / "repositories").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "pivot.api" in text or "fastapi" in text or "starlette" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_repository_sql_does_not_use_bind_parameter_postgres_cast_shorthand() -> None:
    offenders: list[str] = []
    bind_cast = re.compile(r"(?<!:):[A-Za-z_][A-Za-z0-9_]*::")
    for path in (SRC / "infrastructure" / "repositories").glob("*.py"):
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if bind_cast.search(line):
                offenders.append(f"{path.relative_to(ROOT)}:{line_number}")
    assert offenders == []


def test_workers_do_not_embed_queue_sql_or_create_database_engines() -> None:
    offenders: list[str] = []
    for path in (SRC / "workers").glob("*.py"):
        text = path.read_text(encoding="utf-8").lower()
        if any(marker in text for marker in APPLICATION_SQL_MARKERS):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_provider_adapters_do_not_log_payloads_or_secrets() -> None:
    offenders: list[str] = []
    for path in (SRC / "infrastructure" / "providers").glob("*.py"):
        text = path.read_text(encoding="utf-8").lower()
        if any(marker in text for marker in PROVIDER_LOG_MARKERS):
            offenders.append(str(path.relative_to(ROOT)))
        for line_number, line in enumerate(text.splitlines(), start=1):
            if any(marker in line for marker in PROVIDER_LOG_MARKERS) and any(
                marker in line for marker in PROVIDER_PAYLOAD_MARKERS
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{line_number}")
    assert offenders == []


def test_worker_runtime_state_changes_go_through_application_services() -> None:
    service_calls = {
        "workers/agent.py": (
            "self.service.claim_batch(",
            "self.service.heartbeat(",
            "self.service.complete(",
            "self.service.fail(",
            "self.service.recover_stale_leases(",
        ),
        "workers/eval.py": (
            "self.scheduler.claim_job(",
            "self.scheduler.heartbeat(",
            "self.scheduler.complete_job(",
            "self.scheduler.fail_job(",
            "self.evals.execute_queued_run(",
            "self.evals.fail_run(",
        ),
    }
    for relative_path, expected_calls in service_calls.items():
        text = (SRC / relative_path).read_text(encoding="utf-8")
        for expected_call in expected_calls:
            assert expected_call in text


def test_python_backend_dependencies_are_locked_and_not_vcs_or_path_based() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert (ROOT / "uv.lock").exists()
    dependencies = _pyproject_dependency_lines(pyproject)
    assert dependencies
    forbidden_dependency_sources = ("git+", "http://", "https://", "file:", "path =")
    offenders = [
        dependency
        for dependency in dependencies
        if any(source in dependency.lower() for source in forbidden_dependency_sources)
    ]
    assert offenders == []


def test_python_backend_source_does_not_contain_embedded_secrets() -> None:
    offenders: list[str] = []
    for path in [*SRC.rglob("*.py"), *(REPO_ROOT / "scripts").glob("*.py")]:
        text = path.read_text(encoding="utf-8")
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                offenders.append(str(path.relative_to(REPO_ROOT)))
                break
    assert offenders == []





def _pyproject_dependency_lines(pyproject: str) -> list[str]:
    dependencies: list[str] = []
    in_dependency_array = False
    for raw_line in pyproject.splitlines():
        line = raw_line.strip()
        if line in {"dependencies = [", "dev = ["}:
            in_dependency_array = True
            continue
        if in_dependency_array and line == "]":
            in_dependency_array = False
            continue
        if in_dependency_array and line.startswith('"'):
            dependencies.append(line.strip('",'))
    return dependencies
