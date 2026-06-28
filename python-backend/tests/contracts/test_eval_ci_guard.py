from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_eval_ci_guard() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "pivot_eval_ci_guard_test",
        REPO_ROOT / "scripts" / "eval_ci_guard.py",
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["pivot_eval_ci_guard_test"] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop("pivot_eval_ci_guard_test", None)
    return module


def test_eval_ci_guard_watches_python_backend_eval_paths(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    marker = tmp_path / "eval-required"
    monkeypatch.setenv(
        "PIVOT_CHANGED_FILES",
        "\n".join(
            [
                "python-backend/src/pivot/application/eval.py",
                "python-backend/src/pivot/application/knowledge.py",
                "docs/README.md",
            ]
        ),
    )
    monkeypatch.setenv("PIVOT_EVAL_GUARD_MARKER", str(marker))
    monkeypatch.setenv("PIVOT_BACKEND_URL", "http://127.0.0.1:62601/")
    monkeypatch.delenv("PIVOT_EVAL_GUARD_RUN_SMOKE", raising=False)
    module = _load_eval_ci_guard()

    assert module.main() == 0

    output = capsys.readouterr().out
    assert "eval_required=true" in output
    assert "watch python-backend/src/pivot/application/eval.py" in output
    assert "watch python-backend/src/pivot/application/knowledge.py" in output
    assert "backend_url=http://127.0.0.1:62601" in output
    assert "smoke_command=PIVOT_BACKEND_URL=http://127.0.0.1:62601 make eval-system-smoke" in output
    assert marker.read_text(encoding="utf-8").splitlines() == [
        "python-backend/src/pivot/application/eval.py",
        "python-backend/src/pivot/application/knowledge.py",
    ]


def test_eval_ci_guard_clears_marker_when_eval_is_not_required(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    marker = tmp_path / "eval-required"
    marker.write_text("python-backend/src/pivot/application/eval.py\n", encoding="utf-8")
    monkeypatch.setenv("PIVOT_CHANGED_FILES", "docs/README.md\nadmin/app/page.tsx")
    monkeypatch.setenv("PIVOT_EVAL_GUARD_MARKER", str(marker))
    module = _load_eval_ci_guard()

    assert module.main() == 0

    assert "eval_required=false" in capsys.readouterr().out
    assert not marker.exists()
