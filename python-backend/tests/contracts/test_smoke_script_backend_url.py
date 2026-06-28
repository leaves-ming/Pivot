from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


SMOKE_SCRIPT_ENV = [
    ("scripts/agent_runtime_smoke.py", "PIVOT_AGENT_BACKEND_URL"),
    ("scripts/delivery_smoke.py", "PIVOT_DELIVERY_BACKEND_URL"),
    ("scripts/eval_system_smoke.py", "PIVOT_EVAL_BACKEND_URL"),
    ("scripts/perf_smoke.py", "PIVOT_PERF_BACKEND_URL"),
    ("scripts/production_readiness.py", "PIVOT_PRODUCTION_BACKEND_URL"),
    ("scripts/rag_acl_smoke.py", "PIVOT_RAG_ACL_BACKEND_URL"),
    ("scripts/rag_smoke_eval.py", "PIVOT_RAG_EVAL_BACKEND_URL"),
]


def _load_script(script_path: str, module_name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(module_name, REPO_ROOT / script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(module_name, None)
    return module


@pytest.mark.parametrize(("script_path", "specific_env"), SMOKE_SCRIPT_ENV)
def test_backend_smoke_scripts_accept_shared_backend_url(
    monkeypatch: pytest.MonkeyPatch,
    script_path: str,
    specific_env: str,
) -> None:
    monkeypatch.delenv(specific_env, raising=False)
    monkeypatch.setenv("PIVOT_BACKEND_URL", "http://127.0.0.1:62601/")

    module = _load_script(script_path, f"pivot_{Path(script_path).stem}_shared_url")

    assert module.BACKEND_URL == "http://127.0.0.1:62601"


@pytest.mark.parametrize(("script_path", "specific_env"), SMOKE_SCRIPT_ENV)
def test_backend_smoke_scripts_keep_specific_backend_url_precedence(
    monkeypatch: pytest.MonkeyPatch,
    script_path: str,
    specific_env: str,
) -> None:
    monkeypatch.setenv("PIVOT_BACKEND_URL", "http://127.0.0.1:62601/")
    monkeypatch.setenv(specific_env, "http://127.0.0.1:8080/")

    module = _load_script(script_path, f"pivot_{Path(script_path).stem}_specific_url")

    assert module.BACKEND_URL == "http://127.0.0.1:8080"
