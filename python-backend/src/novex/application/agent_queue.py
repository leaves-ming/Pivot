from __future__ import annotations

from typing import Any

from pivot.domain.agent import AgentQueueRun
from pivot.infrastructure.repositories.agent import AgentRepository


class AgentQueueNotFoundError(Exception):
    pass


class AgentQueueApplicationService:
    def __init__(self, repository: AgentRepository) -> None:
        self.repository = repository

    async def claim_batch(
        self,
        *,
        queue: str,
        worker_id: str,
        batch_size: int,
    ) -> list[AgentQueueRun]:
        claimed = await self.repository.claim_agent_queue_runs(
            queue=queue,
            worker_id=worker_id,
            batch_size=max(1, min(batch_size, 100)),
        )
        for item in claimed:
            await self._append_queue_event(
                item,
                "agent.queue.claimed",
                {
                    "worker_id": worker_id,
                    "queue": item.queue,
                    "attempt_count": item.attempt_count,
                },
            )
        return claimed

    async def heartbeat(self, *, queue_id: str, worker_id: str) -> AgentQueueRun:
        item = await self.repository.heartbeat_agent_queue_run(
            queue_id=queue_id,
            worker_id=worker_id,
        )
        if item is None:
            raise AgentQueueNotFoundError("agent queue run")
        return item

    async def complete(
        self,
        *,
        queue_id: str,
        worker_id: str,
        payload: dict[str, Any],
    ) -> AgentQueueRun:
        item = await self.repository.complete_agent_queue_run(
            queue_id=queue_id,
            worker_id=worker_id,
            payload=payload,
        )
        if item is None:
            raise AgentQueueNotFoundError("agent queue run")
        final_answer = str(
            payload.get("final_answer") or "Agent queue worker completed queued run."
        )
        await self.repository.finish_agent_run(
            agent_run_id=item.agent_run_id,
            run_id=item.run_id,
            final_answer=final_answer,
            tenant_id=item.tenant_id,
        )
        await self._append_queue_event(
            item,
            "agent.queue.completed",
            {
                "worker_id": worker_id,
                "queue": item.queue,
                "final_answer": final_answer,
            },
        )
        return item

    async def fail(
        self,
        *,
        queue_id: str,
        worker_id: str,
        error_message: str,
        retry_after_seconds: int,
        payload: dict[str, Any],
    ) -> AgentQueueRun:
        item = await self.repository.fail_agent_queue_run(
            queue_id=queue_id,
            worker_id=worker_id,
            error_message=error_message,
            retry_after_seconds=max(0, min(retry_after_seconds, 3600)),
            payload=payload,
        )
        if item is None:
            raise AgentQueueNotFoundError("agent queue run")
        if item.status == "failed":
            await self.repository.fail_agent_run_records(
                agent_run_id=item.agent_run_id,
                run_id=item.run_id,
                error_message=error_message,
                tenant_id=item.tenant_id,
            )
        await self._append_queue_event(
            item,
            "agent.queue.failed",
            {
                "worker_id": worker_id,
                "queue": item.queue,
                "status": item.status,
                "retryable": item.status == "queued",
                "error_message": error_message,
            },
        )
        return item

    async def cancel(self, *, queue_id: str, worker_id: str, reason: str) -> AgentQueueRun:
        item = await self.repository.cancel_agent_queue_run(
            queue_id=queue_id,
            worker_id=worker_id,
            reason=reason,
        )
        if item is None:
            raise AgentQueueNotFoundError("agent queue run")
        await self._append_queue_event(
            item,
            "agent.queue.cancelled",
            {"worker_id": worker_id, "queue": item.queue, "reason": reason},
        )
        return item

    async def recover_stale_leases(
        self,
        *,
        queue: str,
        stale_after_seconds: int,
    ) -> list[AgentQueueRun]:
        recovered = await self.repository.recover_stale_agent_queue_runs(
            queue=queue,
            stale_after_seconds=max(1, min(stale_after_seconds, 86_400)),
        )
        for item in recovered:
            await self._append_queue_event(
                item,
                "agent.queue.lease_recovered",
                {"queue": item.queue, "previous_worker_id": item.locked_by},
            )
        return recovered

    async def _append_queue_event(
        self,
        item: AgentQueueRun,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        await self.repository.append_queue_outbox(
            tenant_id=item.tenant_id,
            agent_run_id=item.agent_run_id,
            run_id=item.run_id,
            event_type=event_type,
            payload=payload,
        )
