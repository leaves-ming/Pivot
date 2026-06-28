from __future__ import annotations

import asyncio
from typing import Any, Optional, cast

import pytest

from pivot.application.eval import EvalApplicationService
from pivot.application.scheduler import SchedulerApplicationService
from pivot.cli import worker
from pivot.domain.eval import EvalRunDetail, EvalRunSummary
from pivot.domain.scheduler import JobRecord
from pivot.settings import Settings
from pivot.workers import eval as eval_worker
from pivot.workers.eval import EvalWorkerRuntime, EvalWorkerStats


@pytest.mark.asyncio
async def test_eval_worker_run_once_completes_and_fails_jobs() -> None:
    eval_worker.reset_eval_worker_metric_snapshot()
    scheduler = FakeScheduler(
        [
            _job("job-1", {"eval_run_id": "run-1"}),
            _job("job-2", {"eval_run_id": "run-2", "worker_behavior": "fail"}),
        ]
    )
    evals = FakeEvalService(failing_run_ids={"run-2"})
    runtime = EvalWorkerRuntime(
        cast(SchedulerApplicationService, scheduler),
        cast(EvalApplicationService, evals),
        Settings(env="test", database_url="postgresql://example/pivot", worker_batch_size=5),
        "worker-1",
    )

    stats = await runtime.run_once()
    eval_worker.record_eval_worker_iteration(
        worker_id="worker-1",
        stats=stats,
        status="success",
    )
    snapshot = eval_worker.eval_worker_metric_snapshot()

    assert stats == EvalWorkerStats(claimed=2, completed=1, failed=1, skipped=0)
    assert scheduler.claimed == ["eval", "eval", "eval"]
    assert scheduler.heartbeats == ["job-1", "job-2"]
    assert scheduler.completed == [("job-1", "eval run run-1 completed")]
    assert scheduler.failed == [("job-2", "eval worker mock failure")]
    assert evals.executed == ["run-1", "run-2"]
    assert evals.failed == [("run-2", "eval worker mock failure")]
    assert snapshot.iterations_total == 1
    assert snapshot.claimed_total == 2
    assert snapshot.completed_total == 1
    assert snapshot.failed_total == 1
    assert snapshot.last_worker_id == "worker-1"


@pytest.mark.asyncio
async def test_eval_worker_loop_aggregates_iterations_and_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0
    stop_event = asyncio.Event()

    async def fake_run_once(
        _settings: Settings,
        _worker_id: Optional[str],
        _tenant_id: Optional[str] = None,
    ) -> EvalWorkerStats:
        nonlocal calls
        calls += 1
        stop_event.set()
        return EvalWorkerStats(claimed=1, completed=1)

    monkeypatch.setattr(eval_worker, "run_eval_worker_once", fake_run_once)

    stats = await eval_worker.run_eval_worker_loop(
        Settings(env="test", database_url="postgresql://example/pivot"),
        worker_id="worker-1",
        tenant_id="tenant-1",
        stop_event=stop_event,
        sleep=_no_sleep,
    )

    assert calls == 1
    assert stats.claimed == 1
    assert stats.completed == 1


def test_eval_worker_cli_run_once_invokes_runtime(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def fake_run_once(
        _settings: Settings,
        worker_id: Optional[str],
        tenant_id: Optional[str] = None,
    ) -> EvalWorkerStats:
        assert worker_id == "eval-cli"
        assert tenant_id == "tenant-1"
        return EvalWorkerStats(claimed=2, completed=1, failed=1)

    monkeypatch.setattr("pivot.cli.run_eval_worker_once", fake_run_once)

    worker(["eval", "--worker-id", "eval-cli", "--tenant-id", "tenant-1", "--run-once"])

    output = capsys.readouterr().out
    assert "kind=eval mode=run_once" in output
    assert "claimed=2 completed=1 failed=1 skipped=0" in output


async def _no_sleep(_seconds: float) -> None:
    return None


class FakeScheduler:
    def __init__(self, jobs: list[JobRecord]) -> None:
        self.jobs = jobs
        self.claimed: list[str] = []
        self.heartbeats: list[str] = []
        self.completed: list[tuple[str, str]] = []
        self.failed: list[tuple[str, str]] = []

    async def claim_job(self, queue: str, worker_id: str) -> Optional[JobRecord]:
        assert worker_id == "worker-1"
        self.claimed.append(queue)
        return self.jobs.pop(0) if self.jobs else None

    async def heartbeat(self, job_id: str, worker_id: str) -> None:
        assert worker_id == "worker-1"
        self.heartbeats.append(job_id)

    async def complete_job(
        self,
        job_id: str,
        worker_id: str,
        message: str,
    ) -> JobRecord:
        assert worker_id == "worker-1"
        self.completed.append((job_id, message))
        return _job(job_id, status="succeeded")

    async def fail_job(
        self,
        job_id: str,
        worker_id: str,
        error_message: str,
        retry_after_seconds: int,
    ) -> JobRecord:
        assert worker_id == "worker-1"
        assert retry_after_seconds == 10
        self.failed.append((job_id, error_message))
        return _job(job_id, status="queued")


class FakeEvalService:
    def __init__(self, failing_run_ids: set[str]) -> None:
        self.failing_run_ids = failing_run_ids
        self.executed: list[str] = []
        self.failed: list[tuple[str, str]] = []

    async def execute_queued_run(
        self,
        *,
        run_id: str,
        dataset_id: str,
        case_ids: list[str],
        config: dict[str, Any],
    ) -> EvalRunDetail:
        assert dataset_id == "dataset-1"
        assert case_ids == ["case-1"]
        assert config == {"mode": "worker"}
        self.executed.append(run_id)
        if run_id in self.failing_run_ids:
            raise RuntimeError("eval worker mock failure")
        return _run_detail(run_id)

    async def fail_run(self, run_id: str, error_message: str) -> None:
        self.failed.append((run_id, error_message))


def _job(
    job_id: str,
    payload: Optional[dict[str, Any]] = None,
    status: str = "running",
) -> JobRecord:
    return JobRecord(
        id=job_id,
        tenant_id="tenant-1",
        job_type="eval_job",
        queue="eval",
        status=status,
        retry_count=0,
        max_retries=3,
        locked_by="worker-1",
        heartbeat_recorded=True,
        payload={
            "eval_run_id": "run-1",
            "eval_dataset_id": "dataset-1",
            "eval_case_ids": ["case-1"],
            "config": {"mode": "worker"},
            **(payload or {}),
        },
    )


def _run_detail(run_id: str) -> EvalRunDetail:
    return EvalRunDetail(
        run=EvalRunSummary(
            id=run_id,
            eval_dataset_id="dataset-1",
            dataset_code="training_smoke",
            status="succeeded",
            summary={"average_score": 1.0},
            created_by="user-1",
            result_count=0,
            passed_count=0,
            failed_count=0,
            created_at="2026-06-27T00:00:00+00:00",
            finished_at="2026-06-27T00:00:01+00:00",
        ),
        results=[],
    )
