from __future__ import annotations

import asyncio
import logging
import signal
from dataclasses import dataclass
from threading import Lock
from typing import Any, Awaitable, Callable, Optional
from uuid import uuid4

from pivot.api.context import DEFAULT_TENANT_ID
from pivot.application.eval import EVAL_JOB_TYPE, EVAL_QUEUE, EvalApplicationService
from pivot.application.scheduler import SchedulerApplicationService
from pivot.domain.scheduler import JobRecord
from pivot.infrastructure.db import worker_transaction
from pivot.infrastructure.repositories.eval import EvalRepository
from pivot.infrastructure.repositories.scheduler import SchedulerRepository
from pivot.settings import Settings

RETRY_AFTER_SECONDS = 10

logger = logging.getLogger(__name__)


@dataclass
class EvalWorkerStats:
    claimed: int = 0
    completed: int = 0
    failed: int = 0
    skipped: int = 0


@dataclass(frozen=True)
class EvalWorkerMetricSnapshot:
    iterations_total: int
    claimed_total: int
    completed_total: int
    failed_total: int
    skipped_total: int
    last_run_status: str
    last_worker_id: Optional[str]


_metrics_lock = Lock()
_metrics_snapshot = EvalWorkerMetricSnapshot(
    iterations_total=0,
    claimed_total=0,
    completed_total=0,
    failed_total=0,
    skipped_total=0,
    last_run_status="never_run",
    last_worker_id=None,
)


class EvalWorkerRuntime:
    def __init__(
        self,
        scheduler: SchedulerApplicationService,
        evals: EvalApplicationService,
        settings: Settings,
        worker_id: str,
    ) -> None:
        self.scheduler = scheduler
        self.evals = evals
        self.settings = settings
        self.worker_id = worker_id

    async def run_once(self) -> EvalWorkerStats:
        stats = EvalWorkerStats()
        for _ in range(self.settings.worker_batch_size):
            job = await self.scheduler.claim_job(queue=EVAL_QUEUE, worker_id=self.worker_id)
            if job is None:
                break
            stats.claimed += 1
            processed = await self.process_claimed_job(job)
            if processed:
                stats.completed += 1
            else:
                stats.failed += 1
        return stats

    async def process_claimed_job(self, job: JobRecord) -> bool:
        await self.scheduler.heartbeat(job.id, self.worker_id)
        try:
            payload = _eval_payload(job)
            await self.evals.execute_queued_run(
                run_id=payload["eval_run_id"],
                dataset_id=payload["eval_dataset_id"],
                case_ids=payload["eval_case_ids"],
                config=payload["config"],
            )
            await self.scheduler.complete_job(
                job.id,
                self.worker_id,
                f"eval run {payload['eval_run_id']} completed",
            )
            return True
        except Exception as error:
            error_message = str(error) or error.__class__.__name__
            run_id = job.payload.get("eval_run_id")
            if isinstance(run_id, str) and run_id:
                await self.evals.fail_run(run_id, error_message)
            await self.scheduler.fail_job(
                job.id,
                self.worker_id,
                error_message,
                RETRY_AFTER_SECONDS,
            )
            return False


async def run_eval_worker_once(
    settings: Settings,
    worker_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> EvalWorkerStats:
    normalized_worker_id = worker_id or _worker_id()
    normalized_tenant_id = tenant_id or DEFAULT_TENANT_ID
    async with worker_transaction(settings) as session:
        scheduler = SchedulerApplicationService(SchedulerRepository(session, normalized_tenant_id))
        evals = EvalApplicationService(EvalRepository(session, normalized_tenant_id), scheduler)
        runtime = EvalWorkerRuntime(scheduler, evals, settings, normalized_worker_id)
        stats = await runtime.run_once()
    record_eval_worker_iteration(
        worker_id=normalized_worker_id,
        stats=stats,
        status="success",
    )
    return stats


async def run_eval_worker_loop(
    settings: Settings,
    worker_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    stop_event: Optional[asyncio.Event] = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> EvalWorkerStats:
    if stop_event is None:
        stop_event = asyncio.Event()
        _install_signal_handlers(stop_event)

    accumulated = EvalWorkerStats()
    normalized_worker_id = worker_id or _worker_id()
    normalized_tenant_id = tenant_id or DEFAULT_TENANT_ID
    while not stop_event.is_set():
        try:
            stats = await run_eval_worker_once(
                settings,
                normalized_worker_id,
                normalized_tenant_id,
            )
        except Exception:
            logger.exception(
                "eval worker iteration failed",
                extra={"worker_id": normalized_worker_id},
            )
            stats = EvalWorkerStats(skipped=1)
            record_eval_worker_iteration(
                worker_id=normalized_worker_id,
                stats=stats,
                status="failed",
            )
        _merge_stats(accumulated, stats)
        if stats.claimed == 0:
            await sleep(max(settings.agent_worker_poll_interval_seconds, 0.1))
    return accumulated


def record_eval_worker_iteration(
    *,
    worker_id: str,
    stats: EvalWorkerStats,
    status: str,
) -> None:
    global _metrics_snapshot
    with _metrics_lock:
        _metrics_snapshot = EvalWorkerMetricSnapshot(
            iterations_total=_metrics_snapshot.iterations_total + 1,
            claimed_total=_metrics_snapshot.claimed_total + stats.claimed,
            completed_total=_metrics_snapshot.completed_total + stats.completed,
            failed_total=_metrics_snapshot.failed_total + stats.failed,
            skipped_total=_metrics_snapshot.skipped_total + stats.skipped,
            last_run_status=status,
            last_worker_id=worker_id,
        )


def eval_worker_metric_snapshot() -> EvalWorkerMetricSnapshot:
    with _metrics_lock:
        return _metrics_snapshot


def reset_eval_worker_metric_snapshot() -> None:
    global _metrics_snapshot
    with _metrics_lock:
        _metrics_snapshot = EvalWorkerMetricSnapshot(
            iterations_total=0,
            claimed_total=0,
            completed_total=0,
            failed_total=0,
            skipped_total=0,
            last_run_status="never_run",
            last_worker_id=None,
        )


def _eval_payload(job: JobRecord) -> dict[str, Any]:
    if job.job_type != EVAL_JOB_TYPE:
        raise ValueError(f"unsupported eval worker job_type: {job.job_type}")
    run_id = _required_string(job.payload, "eval_run_id")
    dataset_id = _required_string(job.payload, "eval_dataset_id")
    case_ids = job.payload.get("eval_case_ids")
    if not isinstance(case_ids, list):
        raise ValueError("eval_case_ids must be a list")
    config = job.payload.get("config") or {}
    if not isinstance(config, dict):
        raise ValueError("config must be an object")
    return {
        "eval_run_id": run_id,
        "eval_dataset_id": dataset_id,
        "eval_case_ids": [str(case_id) for case_id in case_ids],
        "config": config,
    }


def _required_string(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} is required")
    return value


def _worker_id() -> str:
    return f"pivot-eval-worker-{uuid4()}"


def _merge_stats(target: EvalWorkerStats, item: EvalWorkerStats) -> None:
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
