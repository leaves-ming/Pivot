from __future__ import annotations

import asyncio
from typing import Any, Optional, cast

import pytest

from pivot.application.agent_queue import AgentQueueApplicationService
from pivot.cli import worker
from pivot.domain.agent import AgentQueueRun
from pivot.settings import Settings
from pivot.workers import agent as agent_worker
from pivot.workers.agent import AgentWorkerRuntime, AgentWorkerStats


@pytest.mark.asyncio
async def test_agent_worker_run_once_completes_and_fails_claimed_runs() -> None:
    agent_worker.reset_agent_worker_metric_snapshot()
    service = FakeAgentQueueService(
        claimed=[
            _queue_run("queue-1", payload={"mock_result": {"final_answer": "done"}}),
            _queue_run("queue-2", payload={"worker_behavior": "fail"}),
            _queue_run("queue-3", payload={"mock_error": "route unavailable"}),
        ],
        recovered=[_queue_run("queue-recovered")],
    )
    runtime = AgentWorkerRuntime(
        cast(AgentQueueApplicationService, service),
        Settings(env="test", database_url="postgresql://example/pivot", worker_batch_size=3),
        "worker-1",
    )

    stats = await runtime.run_once()
    agent_worker.record_agent_worker_iteration(
        worker_id="worker-1",
        stats=stats,
        status="success",
    )
    snapshot = agent_worker.agent_worker_metric_snapshot()

    assert stats == AgentWorkerStats(recovered=1, claimed=3, completed=1, failed=2, skipped=0)
    assert snapshot.iterations_total == 1
    assert snapshot.claimed_total == 3
    assert snapshot.last_run_status == "success"
    assert snapshot.last_worker_id == "worker-1"
    assert service.heartbeats == ["queue-1", "queue-2", "queue-3"]
    assert service.completed == [("queue-1", "done")]
    assert service.failed == [
        ("queue-2", "agent worker mock failure requested"),
        ("queue-3", "route unavailable"),
    ]


@pytest.mark.asyncio
async def test_agent_worker_loop_aggregates_iterations_and_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0
    stop_event = asyncio.Event()

    async def fake_run_once(_settings: Settings, _worker_id: Optional[str]) -> AgentWorkerStats:
        nonlocal calls
        calls += 1
        stop_event.set()
        return AgentWorkerStats(claimed=1, completed=1)

    monkeypatch.setattr(agent_worker, "run_agent_worker_once", fake_run_once)

    stats = await agent_worker.run_agent_worker_loop(
        Settings(env="test", database_url="postgresql://example/pivot"),
        worker_id="worker-1",
        stop_event=stop_event,
        sleep=_no_sleep,
    )

    assert calls == 1
    assert stats.claimed == 1
    assert stats.completed == 1


def test_agent_worker_cli_run_once_invokes_runtime(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def fake_run_once(_settings: Settings, worker_id: Optional[str]) -> AgentWorkerStats:
        assert worker_id == "worker-cli"
        return AgentWorkerStats(recovered=1, claimed=2, completed=1, failed=1)

    monkeypatch.setattr("pivot.cli.run_agent_worker_once", fake_run_once)

    worker(["agent", "--worker-id", "worker-cli", "--run-once"])

    output = capsys.readouterr().out
    assert "kind=agent mode=run_once" in output
    assert "claimed=2 completed=1 failed=1 recovered=1 skipped=0" in output


async def _no_sleep(_seconds: float) -> None:
    return None


class FakeAgentQueueService:
    def __init__(self, claimed: list[AgentQueueRun], recovered: list[AgentQueueRun]) -> None:
        self.claimed_items = claimed
        self.recovered_items = recovered
        self.heartbeats: list[str] = []
        self.completed: list[tuple[str, str]] = []
        self.failed: list[tuple[str, str]] = []

    async def recover_stale_leases(
        self,
        *,
        queue: str,
        stale_after_seconds: int,
    ) -> list[AgentQueueRun]:
        assert queue == "agent"
        assert stale_after_seconds == 300
        return self.recovered_items

    async def claim_batch(
        self,
        *,
        queue: str,
        worker_id: str,
        batch_size: int,
    ) -> list[AgentQueueRun]:
        assert queue == "agent"
        assert worker_id == "worker-1"
        assert batch_size == 3
        return self.claimed_items

    async def heartbeat(self, *, queue_id: str, worker_id: str) -> AgentQueueRun:
        assert worker_id == "worker-1"
        self.heartbeats.append(queue_id)
        return _queue_run(queue_id)

    async def complete(
        self,
        *,
        queue_id: str,
        worker_id: str,
        payload: dict[str, Any],
    ) -> AgentQueueRun:
        assert worker_id == "worker-1"
        self.completed.append((queue_id, str(payload["final_answer"])))
        return _queue_run(queue_id, status="succeeded", payload=payload)

    async def fail(
        self,
        *,
        queue_id: str,
        worker_id: str,
        error_message: str,
        retry_after_seconds: int,
        payload: dict[str, Any],
    ) -> AgentQueueRun:
        assert worker_id == "worker-1"
        assert retry_after_seconds == 10
        assert payload["worker_behavior"] == "mock_failure"
        self.failed.append((queue_id, error_message))
        return _queue_run(queue_id, status="queued", payload=payload)


def _queue_run(
    queue_id: str,
    status: str = "claimed",
    payload: Optional[dict[str, Any]] = None,
) -> AgentQueueRun:
    return AgentQueueRun(
        id=queue_id,
        tenant_id="tenant-1",
        agent_run_id=f"agent-run-{queue_id}",
        run_id=f"run-{queue_id}",
        queue="agent",
        status=status,
        priority=100,
        attempt_count=1,
        max_attempts=3,
        locked_by="worker-1",
        locked_at="2026-06-27T00:00:00+00:00",
        heartbeat_at="2026-06-27T00:01:00+00:00",
        completed_at=None,
        error_message=None,
        payload=payload or {},
        created_at="2026-06-27T00:00:00+00:00",
        updated_at="2026-06-27T00:01:00+00:00",
    )
