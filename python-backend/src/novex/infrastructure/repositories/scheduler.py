from __future__ import annotations

import json
from typing import Any, Mapping, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.scheduler import DeadLetterRecord, JobRecord
from pivot.infrastructure.repositories.base import Repository, json_object


class SchedulerRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def enqueue_job(
        self,
        job_type: str,
        queue: str,
        status: str = "queued",
        max_retries: int = 3,
        description: str = "",
        payload: Optional[dict[str, object]] = None,
    ) -> JobRecord:
        payload_json = json.dumps(payload or {"description": description})
        result = await self.session.execute(
            text(
                """
                INSERT INTO sys_job (
                    tenant_id,
                    job_type,
                    queue,
                    status,
                    max_retries,
                    payload
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :job_type,
                    :queue,
                    :status,
                    :max_retries,
                    CAST(:payload AS jsonb)
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    job_type,
                    queue,
                    status,
                    retry_count,
                    max_retries,
                    locked_by,
                    heartbeat_at IS NOT NULL AS heartbeat_recorded,
                    payload
                """
            ),
            {
                **self.tenant_bindings,
                "job_type": job_type,
                "queue": queue,
                "status": status,
                "max_retries": max_retries,
                "payload": payload_json,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        return _job_from_row(row)

    async def claim_job(
        self,
        queue: str,
        worker_id: str,
        running_status: str = "running",
        queued_status: str = "queued",
    ) -> Optional[JobRecord]:
        result = await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET status = :running_status,
                    locked_by = :worker_id,
                    locked_at = now(),
                    heartbeat_at = now(),
                    updated_at = now()
                WHERE id = (
                    SELECT id
                    FROM sys_job
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND queue = :queue
                      AND status = :queued_status
                      AND run_after <= now()
                    ORDER BY priority DESC, created_at ASC
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    job_type,
                    queue,
                    status,
                    retry_count,
                    max_retries,
                    locked_by,
                    heartbeat_at IS NOT NULL AS heartbeat_recorded,
                    payload
                """
            ),
            {
                **self.tenant_bindings,
                "queue": queue,
                "worker_id": worker_id,
                "running_status": running_status,
                "queued_status": queued_status,
            },
        )
        row = result.mappings().first()
        if row is None:
            return None
        self.require_tenant_guard().assert_row(row)
        return _job_from_row(row)

    async def claim_specific_job(
        self,
        job_id: str,
        worker_id: str,
        running_status: str = "running",
        queued_status: str = "queued",
    ) -> Optional[JobRecord]:
        result = await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET status = :running_status,
                    locked_by = :worker_id,
                    locked_at = now(),
                    heartbeat_at = now(),
                    updated_at = now()
                WHERE id = CAST(:job_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                  AND status = :queued_status
                  AND run_after <= now()
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    job_type,
                    queue,
                    status,
                    retry_count,
                    max_retries,
                    locked_by,
                    heartbeat_at IS NOT NULL AS heartbeat_recorded,
                    payload
                """
            ),
            {
                **self.tenant_bindings,
                "job_id": job_id,
                "worker_id": worker_id,
                "running_status": running_status,
                "queued_status": queued_status,
            },
        )
        row = result.mappings().first()
        if row is None:
            return None
        self.require_tenant_guard().assert_row(row)
        return _job_from_row(row)

    async def heartbeat(
        self,
        job_id: str,
        worker_id: str,
        running_status: str = "running",
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET heartbeat_at = now(), updated_at = now()
                WHERE id = CAST(:job_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                  AND status = :running_status
                  AND locked_by = :worker_id
                """
            ),
            {
                **self.tenant_bindings,
                "job_id": job_id,
                "worker_id": worker_id,
                "running_status": running_status,
            },
        )

    async def complete_job(
        self,
        job_id: str,
        worker_id: str,
        message: str,
        succeeded_status: str = "succeeded",
        running_status: str = "running",
    ) -> JobRecord:
        result = await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET status = :succeeded_status,
                    result = jsonb_build_object('message', :message),
                    completed_at = now(),
                    locked_by = NULL,
                    locked_at = NULL,
                    updated_at = now()
                WHERE id = CAST(:job_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                  AND status = :running_status
                  AND locked_by = :worker_id
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    job_type,
                    queue,
                    status,
                    retry_count,
                    max_retries,
                    locked_by,
                    heartbeat_at IS NOT NULL AS heartbeat_recorded,
                    payload
                """
            ),
            {
                **self.tenant_bindings,
                "job_id": job_id,
                "worker_id": worker_id,
                "message": message,
                "succeeded_status": succeeded_status,
                "running_status": running_status,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        return _job_from_row(row)

    async def running_job(
        self,
        job_id: str,
        worker_id: str,
        running_status: str = "running",
    ) -> JobRecord:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    job_type,
                    queue,
                    status,
                    retry_count,
                    max_retries,
                    locked_by,
                    heartbeat_at IS NOT NULL AS heartbeat_recorded,
                    payload
                FROM sys_job
                WHERE id = CAST(:job_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                  AND status = :running_status
                  AND locked_by = :worker_id
                """
            ),
            {
                **self.tenant_bindings,
                "job_id": job_id,
                "worker_id": worker_id,
                "running_status": running_status,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        return _job_from_row(row)

    async def release_for_retry(
        self,
        job_id: str,
        worker_id: str,
        error_message: str,
        retry_after_seconds: int,
        queued_status: str = "queued",
    ) -> JobRecord:
        result = await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET status = :queued_status,
                    retry_count = retry_count + 1,
                    error_message = :error_message,
                    run_after = now() + (:retry_after_seconds * interval '1 second'),
                    locked_by = NULL,
                    locked_at = NULL,
                    updated_at = now()
                WHERE id = CAST(:job_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                  AND locked_by = :worker_id
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    job_type,
                    queue,
                    status,
                    retry_count,
                    max_retries,
                    locked_by,
                    heartbeat_at IS NOT NULL AS heartbeat_recorded,
                    payload
                """
            ),
            {
                **self.tenant_bindings,
                "job_id": job_id,
                "worker_id": worker_id,
                "error_message": error_message,
                "retry_after_seconds": retry_after_seconds,
                "queued_status": queued_status,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        return _job_from_row(row)

    async def move_to_dead_letter(
        self,
        current: JobRecord,
        worker_id: str,
        reason: str,
        dead_letter_status: str = "dead_letter",
    ) -> JobRecord:
        result = await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET status = :dead_letter_status,
                    retry_count = retry_count + 1,
                    error_message = :reason,
                    failed_at = now(),
                    dead_letter_at = now(),
                    locked_by = NULL,
                    locked_at = NULL,
                    updated_at = now()
                WHERE id = CAST(:job_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                  AND locked_by = :worker_id
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    job_type,
                    queue,
                    status,
                    retry_count,
                    max_retries,
                    locked_by,
                    heartbeat_at IS NOT NULL AS heartbeat_recorded,
                    payload
                """
            ),
            {
                **self.tenant_bindings,
                "job_id": current.id,
                "worker_id": worker_id,
                "reason": reason,
                "dead_letter_status": dead_letter_status,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        return _job_from_row(row)

    async def insert_dead_letter(self, job_id: str, reason: str) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO sys_job_dead_letter (
                    job_id,
                    tenant_id,
                    job_type,
                    queue,
                    reason,
                    payload
                )
                SELECT
                    id,
                    tenant_id,
                    job_type,
                    queue,
                    :reason,
                    payload
                FROM sys_job
                WHERE id = CAST(:job_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                ON CONFLICT (job_id) DO NOTHING
                """
            ),
            {**self.tenant_bindings, "job_id": job_id, "reason": reason},
        )

    async def dead_letter_for_job(self, job_id: str) -> DeadLetterRecord:
        result = await self.session.execute(
            text(
                """
                SELECT
                    dead_letter.id::text AS id,
                    dead_letter.job_id::text AS job_id,
                    dead_letter.reason
                FROM sys_job_dead_letter dead_letter
                JOIN sys_job job ON job.id = dead_letter.job_id
                WHERE dead_letter.job_id = CAST(:job_id AS uuid)
                  AND job.tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "job_id": job_id},
        )
        row = result.mappings().one()
        dead_letter: DeadLetterRecord = DeadLetterRecord.model_validate(dict(row))
        return dead_letter


def _job_from_row(row: Mapping[str, Any]) -> JobRecord:
    values = dict(row)
    values["payload"] = json_object(values.get("payload"))
    job: JobRecord = JobRecord.model_validate(values)
    return job
