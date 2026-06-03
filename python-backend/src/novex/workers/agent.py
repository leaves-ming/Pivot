from __future__ import annotations

import asyncio
import logging
import signal
from dataclasses import dataclass
from threading import Lock
from typing import Awaitable, Callable, Optional
from uuid import uuid4

from pivot.application.agent_queue import AgentQueueApplicationService
from pivot.domain.agent import AgentQueueRun
from pivot.infrastructure.db import worker_transaction
from pivot.infrastructure.repositories.agent import AgentRepository
from pivot.settings import Settings

AGENT_QUEUE = "agent"
RETRY_AFTER_SECONDS = 10

logger = logging.getLogger(__name__)


@dataclass
class AgentWorkerStats:
    recovered: int = 0
    claimed: int = 0
    completed: int = 0
    failed: int = 0
    skipped: int = 0


@dataclass(frozen=True)
class AgentWorkerMetricSnapshot:
    iterations_total: int
    recovered_total: int
    claimed_total: int
    completed_total: int
    failed_total: int
    skipped_total: int
    last_run_status: str
    last_worker_id: Optional[str]


_metrics_lock = Lock()
_metrics_snapshot = AgentWorkerMetricSnapshot(
    iterations_total=0,
    recovered_total=0,
    claimed_total=0,
    completed_total=0,
    failed_total=0,
    skipped_total=0,
    last_run_status="never_run",
    last_worker_id=None,
)


class AgentWorkerRuntime:
    def __init__(
        self,
        service: AgentQueueApplicationService,
        settings: Settings,
        worker_id: str,
    ) -> None:
        self.service = service
        self.settings = settings
        self.worker_id = worker_id

    async def run_once(self) -> AgentWorkerStats:
        stats = AgentWorkerStats()
        recovered = await self.service.recover_stale_leases(
            queue=AGENT_QUEUE,
            stale_after_seconds=self.settings.provider_lease_timeout_seconds,
        )
        stats.recovered = len(recovered)

        claimed = await self.service.claim_batch(
            queue=AGENT_QUEUE,
            worker_id=self.worker_id,
            batch_size=self.settings.worker_batch_size,
        )
        stats.claimed = len(claimed)
        for item in claimed:
            processed = await self.process_claimed_run(item)
            if processed:
                stats.completed += 1
            else:
                stats.failed += 1
        return stats

    async def process_claimed_run(self, item: AgentQueueRun) -> bool:
        await self.service.heartbeat(queue_id=item.id, worker_id=self.worker_id)
        error_message = _mock_error_message(item)
        if error_message is not None:
            await self.service.fail(
                queue_id=item.id,
                worker_id=self.worker_id,
                error_message=error_message,
                retry_after_seconds=RETRY_AFTER_SECONDS,
                payload={
                    "worker": "python_agent_worker",
                    "worker_behavior": "mock_failure",
                },
            )
            return False

        final_answer = _mock_final_answer(item)
        await self.service.complete(
            queue_id=item.id,
            worker_id=self.worker_id,
            payload={
                "worker": "python_agent_worker",
                "worker_behavior": "mock_success",
                "final_answer": final_answer,
            },
        )
        return True


async def run_agent_worker_once(
    settings: Settings,
    worker_id: Optional[str] = None,
) -> AgentWorkerStats:
    normalized_worker_id = worker_id or _worker_id()
    async with worker_transaction(settings) as session:
        service = AgentQueueApplicationService(AgentRepository(session))
        runtime = AgentWorkerRuntime(service, settings, normalized_worker_id)
        stats = await runtime.run_once()
    record_agent_worker_iteration(
        worker_id=normalized_worker_id,
        stats=stats,
        status="success",
    )
    return stats


async def run_agent_worker_loop(
    settings: Settings,
    worker_id: Optional[str] = None,
    stop_event: Optional[asyncio.Event] = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> AgentWorkerStats:
    if stop_event is None:
        stop_event = asyncio.Event()
        _install_signal_handlers(stop_event)

    accumulated = AgentWorkerStats()
    normalized_worker_id = worker_id or _worker_id()
    while not stop_event.is_set():
        try:
            stats = await run_agent_worker_once(settings, normalized_worker_id)
        except Exception:
            logger.exception(
                "agent worker iteration failed",
                extra={"worker_id": normalized_worker_id},
            )
            stats = AgentWorkerStats(skipped=1)
            record_agent_worker_iteration(
                worker_id=normalized_worker_id,
                stats=stats,
                status="failed",
            )
        _merge_stats(accumulated, stats)
        if stats.claimed == 0:
            await sleep(max(settings.agent_worker_poll_interval_seconds, 0.1))
    return accumulated


def record_agent_worker_iteration(
    *,
    worker_id: str,
    stats: AgentWorkerStats,
    status: str,
) -> None:
    global _metrics_snapshot
    with _metrics_lock:
        _metrics_snapshot = AgentWorkerMetricSnapshot(
            iterations_total=_metrics_snapshot.iterations_total + 1,
            recovered_total=_metrics_snapshot.recovered_total + stats.recovered,
            claimed_total=_metrics_snapshot.claimed_total + stats.claimed,
            completed_total=_metrics_snapshot.completed_total + stats.completed,
            failed_total=_metrics_snapshot.failed_total + stats.failed,
            skipped_total=_metrics_snapshot.skipped_total + stats.skipped,
            last_run_status=status,
            last_worker_id=worker_id,
        )


def agent_worker_metric_snapshot() -> AgentWorkerMetricSnapshot:
    with _metrics_lock:
        return _metrics_snapshot


def reset_agent_worker_metric_snapshot() -> None:
    global _metrics_snapshot
    with _metrics_lock:
        _metrics_snapshot = AgentWorkerMetricSnapshot(
            iterations_total=0,
            recovered_total=0,
            claimed_total=0,
            completed_total=0,
            failed_total=0,
            skipped_total=0,
            last_run_status="never_run",
            last_worker_id=None,
        )


def _mock_error_message(item: AgentQueueRun) -> Optional[str]:
    behavior = item.payload.get("worker_behavior")
    if behavior == "fail":
        return "agent worker mock failure requested"
    mock_error = item.payload.get("mock_error")
    return str(mock_error) if isinstance(mock_error, str) and mock_error else None


def _mock_final_answer(item: AgentQueueRun) -> str:
    mock_result = item.payload.get("mock_result")
    if isinstance(mock_result, dict):
        final_answer = mock_result.get("final_answer")
        if isinstance(final_answer, str) and final_answer:
            return final_answer
    final_answer = item.payload.get("final_answer")
    if isinstance(final_answer, str) and final_answer:
        return final_answer
    return "Agent queue worker completed queued run."


def _worker_id() -> str:
    return f"pivot-agent-worker-{uuid4()}"


def _merge_stats(target: AgentWorkerStats, item: AgentWorkerStats) -> None:
    target.recovered += item.recovered
    target.claimed += item.claimed
    target.completed += item.completed
    target.failed += item.failed
    target.skipped += item.skipped


def _install_signal_handlers(stop_event: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except (NotImplementedError, RuntimeError):
            signal.signal(sig, lambda _signum, _frame: stop_event.set())
