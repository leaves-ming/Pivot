from __future__ import annotations

from typing import Optional

from pivot.domain.scheduler import (
    JobContract,
    JobRecord,
    JobSmokeResult,
    RetryPolicy,
)
from pivot.infrastructure.repositories.scheduler import SchedulerRepository

MOCK_QUEUE = "default"
MOCK_WORKER_ID = "pivot-backend-dev-worker"
RESERVED_JOB_TYPES = ["parser_job", "embedding_job", "media_job", "eval_job"]


class SchedulerApplicationService:
    def __init__(self, repository: SchedulerRepository) -> None:
        self.repository = repository

    async def enqueue_job(
        self,
        job_type: str,
        queue: str,
        status: str = "queued",
        max_retries: int = 3,
        description: str = "",
        payload: Optional[dict[str, object]] = None,
    ) -> JobRecord:
        return await self.repository.enqueue_job(
            job_type=job_type,
            queue=queue,
            status=status,
            max_retries=max_retries,
            description=description,
            payload=payload,
        )

    async def claim_job(self, queue: str, worker_id: str) -> Optional[JobRecord]:
        return await self.repository.claim_job(queue=queue, worker_id=worker_id)

    async def claim_specific_job(
        self,
        job_id: str,
        worker_id: str,
    ) -> Optional[JobRecord]:
        return await self.repository.claim_specific_job(
            job_id=job_id,
            worker_id=worker_id,
        )

    async def heartbeat(self, job_id: str, worker_id: str) -> None:
        await self.repository.heartbeat(job_id=job_id, worker_id=worker_id)

    async def complete_job(
        self,
        job_id: str,
        worker_id: str,
        message: str,
    ) -> JobRecord:
        return await self.repository.complete_job(
            job_id=job_id,
            worker_id=worker_id,
            message=message,
        )

    async def fail_job(
        self,
        job_id: str,
        worker_id: str,
        error_message: str,
        retry_after_seconds: int,
    ) -> JobRecord:
        current = await self.repository.running_job(job_id=job_id, worker_id=worker_id)
        if current.retry_count + 1 >= current.max_retries:
            job = await self.repository.move_to_dead_letter(
                current=current,
                worker_id=worker_id,
                reason=error_message,
            )
            await self.repository.insert_dead_letter(job_id=current.id, reason=error_message)
            return job

        return await self.repository.release_for_retry(
            job_id=job_id,
            worker_id=worker_id,
            error_message=error_message,
            retry_after_seconds=retry_after_seconds,
        )

    async def run_mock_job_flow(self) -> JobSmokeResult:
        contract = JobContract(
            queue=MOCK_QUEUE,
            job_type="parser_job",
            worker_id=MOCK_WORKER_ID,
        )
        retry_policy = RetryPolicy(max_retries=2, retry_after_seconds=0)

        enqueued = await self.enqueue_job(
            job_type=contract.job_type,
            queue=contract.queue,
            max_retries=retry_policy.max_retries,
            description="parse document",
        )
        claimed = await self._claim_required(contract.queue, contract.worker_id)
        await self.heartbeat(claimed.id, contract.worker_id)
        completed = await self.complete_job(
            claimed.id,
            contract.worker_id,
            "parse complete",
        )

        retry_seed = await self.enqueue_job(
            job_type="embedding_job",
            queue=contract.queue,
            max_retries=retry_policy.max_retries,
            description="embed chunks",
        )
        retry_claim = await self._claim_specific_required(
            retry_seed.id,
            contract.worker_id,
        )
        retry_job = await self.fail_job(
            retry_claim.id,
            contract.worker_id,
            "transient embedding provider error",
            retry_policy.retry_after_seconds,
        )
        retry_claim = await self._claim_specific_required(
            retry_job.id,
            contract.worker_id,
        )
        dead_letter_job = await self.fail_job(
            retry_claim.id,
            contract.worker_id,
            "permanent embedding provider error",
            retry_policy.retry_after_seconds,
        )
        dead_letter = await self.repository.dead_letter_for_job(dead_letter_job.id)

        return JobSmokeResult(
            contract=contract,
            reserved_job_types=RESERVED_JOB_TYPES,
            retry_policy=retry_policy,
            enqueued=enqueued,
            claimed=claimed,
            completed=completed,
            retry_job=retry_job,
            dead_letter_job=dead_letter_job,
            dead_letter=dead_letter,
        )

    async def _claim_required(self, queue: str, worker_id: str) -> JobRecord:
        job = await self.claim_job(queue=queue, worker_id=worker_id)
        if job is None:
            raise LookupError("no claimable job was found")
        return job

    async def _claim_specific_required(self, job_id: str, worker_id: str) -> JobRecord:
        job = await self.claim_specific_job(job_id=job_id, worker_id=worker_id)
        if job is None:
            raise LookupError("no claimable job was found")
        return job
