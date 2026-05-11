from __future__ import annotations

import json
from typing import Any, Mapping, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.agent import (
    AgentQueueRun,
    AgentRunSummary,
    AgentSummary,
    AgentTraceEvent,
    ApprovalQueueItem,
    ProviderCallLeaseSummary,
)
from pivot.infrastructure.repositories.base import Repository, json_object

PROVIDER_CALL_LEASE_SUMMARY_SQL = """
    SELECT
        id::text AS id,
        tenant_id::text AS tenant_id,
        run_id::text AS run_id,
        agent_run_id::text AS agent_run_id,
        step_id::text AS step_id,
        model_profile_id::text AS model_profile_id,
        provider_type,
        provider_request_id,
        lease_owner,
        status,
        heartbeat_at::text AS heartbeat_at,
        expires_at::text AS expires_at,
        cancel_requested_at::text AS cancel_requested_at,
        completed_at::text AS completed_at,
        error_message,
        metadata,
        created_at::text AS created_at,
        updated_at::text AS updated_at
    FROM ai_provider_call_lease
    WHERE tenant_id = CAST(:tenant_id AS uuid)
"""

AGENT_SUMMARY_SQL = """
    SELECT
        agent.id::text AS id,
        agent.code,
        agent.name,
        agent.description,
        agent.system_prompt,
        agent.enabled,
        COALESCE(memory.policy, '{}'::jsonb) AS memory_policy,
        COALESCE(budget.policy, '{}'::jsonb) AS budget_policy,
        COALESCE(route.policy, '{}'::jsonb) AS model_route_policy,
        COUNT(DISTINCT tool_binding.id)::bigint AS tool_count,
        COUNT(DISTINCT skill_binding.id)::bigint AS skill_count,
        agent.created_at::text AS created_at,
        agent.updated_at::text AS updated_at
    FROM ai_agent agent
    LEFT JOIN ai_agent_memory_policy memory ON memory.agent_id = agent.id
    LEFT JOIN ai_agent_budget_policy budget ON budget.agent_id = agent.id
    LEFT JOIN ai_agent_model_route_policy route ON route.agent_id = agent.id
    LEFT JOIN ai_agent_tool_binding tool_binding
        ON tool_binding.agent_id = agent.id
       AND tool_binding.enabled = true
    LEFT JOIN ai_agent_skill_binding skill_binding
        ON skill_binding.agent_id = agent.id
       AND skill_binding.enabled = true
    WHERE agent.tenant_id = CAST(:tenant_id AS uuid)
    GROUP BY agent.id, memory.policy, budget.policy, route.policy
"""

AGENT_RUN_SUMMARY_SQL = """
    SELECT
        id::text AS id,
        tenant_id::text AS tenant_id,
        agent_id::text AS agent_id,
        run_id::text AS run_id,
        status,
        intent,
        input,
        output,
        current_step,
        final_answer,
        pending_action,
        created_at::text AS created_at,
        updated_at::text AS updated_at,
        finished_at::text AS finished_at
    FROM ai_agent_run
    WHERE tenant_id = CAST(:tenant_id AS uuid)
"""

AGENT_QUEUE_RUN_SELECT_SQL = """
    id::text AS id,
    tenant_id::text AS tenant_id,
    agent_run_id::text AS agent_run_id,
    run_id::text AS run_id,
    queue,
    status,
    priority,
    attempt_count,
    max_attempts,
    locked_by,
    locked_at::text AS locked_at,
    heartbeat_at::text AS heartbeat_at,
    completed_at::text AS completed_at,
    error_message,
    payload,
    created_at::text AS created_at,
    updated_at::text AS updated_at
"""


class AgentRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: Optional[str] = None) -> None:
        super().__init__(session, tenant_id)

    async def list_agents(self) -> list[AgentSummary]:
        result = await self.session.execute(
            text(
                f"""
                {AGENT_SUMMARY_SQL}
                ORDER BY agent.updated_at DESC
                """
            ),
            self.tenant_bindings,
        )
        return [_agent_from_row(row) for row in result.mappings().all()]

    async def list_runs(self) -> list[AgentRunSummary]:
        result = await self.session.execute(
            text(
                f"""
                {AGENT_RUN_SUMMARY_SQL}
                ORDER BY created_at DESC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        for row in rows:
            guard.assert_row(row)
        return [_agent_run_from_row(row) for row in rows]

    async def find_run(self, agent_run_id: str) -> Optional[AgentRunSummary]:
        result = await self.session.execute(
            text(
                f"""
                {AGENT_RUN_SUMMARY_SQL}
                  AND id = CAST(:agent_run_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "agent_run_id": agent_run_id},
        )
        row = result.mappings().first()
        if row is None:
            return None
        self.require_tenant_guard().assert_row(row)
        return _agent_run_from_row(row)

    async def list_approval_queue(self) -> list[ApprovalQueueItem]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    agent_run.tenant_id::text AS tenant_id,
                    COALESCE(pause.id::text, agent_run.id::text) AS id,
                    agent_run.id::text AS agent_run_id,
                    agent_run.run_id::text AS run_id,
                    agent_run.agent_id::text AS agent_id,
                    agent.code AS agent_code,
                    agent.name AS agent_name,
                    agent_run.status,
                    agent_run.intent,
                    agent_run.pending_action,
                    pause.id::text AS pause_id,
                    pause.step_id::text AS step_id,
                    pause.pause_reason,
                    COALESCE(pause.requested_input_schema, '{}'::jsonb)
                        AS requested_input_schema,
                    pause.expires_at::text AS expires_at,
                    COALESCE(pause.created_at, agent_run.updated_at)::text AS requested_at,
                    agent_run.updated_at::text AS updated_at
                FROM ai_agent_run agent_run
                JOIN ai_agent agent ON agent.id = agent_run.agent_id
                LEFT JOIN LATERAL (
                    SELECT
                        id,
                        step_id,
                        pause_reason,
                        requested_input_schema,
                        expires_at,
                        created_at
                    FROM ai_run_pause
                    WHERE run_id = agent_run.run_id
                      AND resumed_at IS NULL
                      AND (expires_at IS NULL OR expires_at > now())
                    ORDER BY created_at DESC
                    LIMIT 1
                ) pause ON true
                WHERE agent_run.tenant_id = CAST(:tenant_id AS uuid)
                  AND agent.tenant_id = CAST(:tenant_id AS uuid)
                  AND agent_run.status = 'waiting_approval'
                ORDER BY requested_at ASC, agent_run.created_at ASC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        for row in rows:
            guard.assert_row(row)
        return [_approval_queue_item_from_row(row) for row in rows]

    async def list_trace_events(self, agent_run_id: str) -> list[AgentTraceEvent]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    tenant_id::text AS tenant_id,
                    id::text AS id,
                    agent_run_id::text AS agent_run_id,
                    run_id::text AS run_id,
                    step_id::text AS step_id,
                    sequence_no,
                    event_type,
                    payload,
                    created_at::text AS created_at
                FROM ai_agent_trace
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND agent_run_id = CAST(:agent_run_id AS uuid)
                ORDER BY sequence_no ASC
                """
            ),
            {**self.tenant_bindings, "agent_run_id": agent_run_id},
        )
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        for row in rows:
            guard.assert_row(row)
        return [_trace_event_from_row(row) for row in rows]

    async def insert_run(
        self,
        *,
        user_id: str,
        budget_policy: dict[str, Any],
        trace_id: str,
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_run (
                    tenant_id,
                    run_type,
                    status,
                    source_type,
                    created_by,
                    budget_policy,
                    trace_id,
                    started_at
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    'agent',
                    'running',
                    'agent_runtime',
                    CAST(:user_id AS uuid),
                    CAST(:budget_policy AS jsonb),
                    :trace_id,
                    now()
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "budget_policy": json.dumps(budget_policy),
                "trace_id": trace_id,
            },
        )
        run_id = result.scalar_one_or_none()
        if run_id is None:
            raise ValueError("insert_run did not return an id")
        return str(run_id)

    async def insert_agent_run(
        self,
        *,
        agent_id: str,
        run_id: str,
        intent: str,
        input_text: str,
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_agent_run (
                    tenant_id,
                    agent_id,
                    run_id,
                    status,
                    intent,
                    input,
                    output,
                    current_step
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:agent_id AS uuid),
                    CAST(:run_id AS uuid),
                    'running',
                    :intent,
                    CAST(:input AS jsonb),
                    '{}'::jsonb,
                    0
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "agent_id": agent_id,
                "run_id": run_id,
                "intent": intent,
                "input": json.dumps({"text": input_text}),
            },
        )
        agent_run_id = result.scalar_one_or_none()
        if agent_run_id is None:
            raise ValueError("insert_agent_run did not return an id")
        return str(agent_run_id)

    async def append_step(
        self,
        *,
        run_id: str,
        step_type: str,
        input_payload: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_run_step (
                    run_id,
                    step_type,
                    status,
                    input_ref,
                    started_at
                )
                VALUES (
                    CAST(:run_id AS uuid),
                    :step_type,
                    'running',
                    :input_ref,
                    now()
                )
                RETURNING id::text
                """
            ),
            {
                "run_id": run_id,
                "step_type": step_type,
                "input_ref": f"json://{json.dumps(input_payload)}",
            },
        )
        step_id = result.scalar_one_or_none()
        if step_id is None:
            raise ValueError("append_step did not return an id")
        return str(step_id)

    async def finish_step(
        self,
        *,
        step_id: str,
        status: str,
        output: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_run_step
                SET status = :status,
                    output_ref = :output_ref,
                    finished_at = CASE
                        WHEN :status IN ('succeeded', 'failed', 'waiting_approval', 'paused')
                        THEN now()
                        ELSE finished_at
                    END,
                    latency_ms = COALESCE(latency_ms, 1)
                WHERE id = CAST(:step_id AS uuid)
                """
            ),
            {
                "step_id": step_id,
                "status": status,
                "output_ref": f"json://{json.dumps(output)}",
            },
        )

    async def append_trace(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        step_id: Optional[str],
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_run_event (
                    run_id,
                    step_id,
                    event_type,
                    sequence_no,
                    payload
                )
                VALUES (
                    CAST(:run_id AS uuid),
                    CAST(:step_id AS uuid),
                    :event_type,
                    (
                        SELECT COALESCE(MAX(sequence_no), 0)::bigint + 1
                        FROM ai_run_event
                        WHERE run_id = CAST(:run_id AS uuid)
                    ),
                    CAST(:payload AS jsonb)
                )
                """
            ),
            {
                "run_id": run_id,
                "step_id": step_id,
                "event_type": event_type,
                "payload": json.dumps(payload),
            },
        )
        await self.session.execute(
            text(
                """
                INSERT INTO ai_agent_trace (
                    tenant_id,
                    agent_run_id,
                    run_id,
                    step_id,
                    sequence_no,
                    event_type,
                    payload
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:agent_run_id AS uuid),
                    CAST(:run_id AS uuid),
                    CAST(:step_id AS uuid),
                    (
                        SELECT COALESCE(MAX(sequence_no), 0)::bigint + 1
                        FROM ai_agent_trace
                        WHERE agent_run_id = CAST(:agent_run_id AS uuid)
                    ),
                    :event_type,
                    CAST(:payload AS jsonb)
                )
                """
            ),
            {
                **self.tenant_bindings,
                "agent_run_id": agent_run_id,
                "run_id": run_id,
                "step_id": step_id,
                "event_type": event_type,
                "payload": json.dumps(payload),
            },
        )

    async def upsert_queue_state(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        status: str,
        payload: dict[str, Any],
        tenant_id: Optional[str] = None,
    ) -> None:
        tenant_bindings = (
            {"tenant_id": tenant_id} if tenant_id is not None else self.tenant_bindings
        )
        await self.session.execute(
            text(
                """
                INSERT INTO ai_agent_run_queue (
                    tenant_id,
                    agent_run_id,
                    run_id,
                    status,
                    payload,
                    heartbeat_at,
                    completed_at
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:agent_run_id AS uuid),
                    CAST(:run_id AS uuid),
                    :status,
                    CAST(:payload AS jsonb),
                    now(),
                    CASE
                        WHEN :status IN ('succeeded', 'failed', 'cancelled') THEN now()
                        ELSE NULL
                    END
                )
                ON CONFLICT (agent_run_id)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    payload = EXCLUDED.payload,
                    heartbeat_at = now(),
                    completed_at = CASE
                        WHEN EXCLUDED.status IN ('succeeded', 'failed', 'cancelled') THEN now()
                        ELSE NULL
                    END,
                    updated_at = now()
                """
            ),
            {
                **tenant_bindings,
                "agent_run_id": agent_run_id,
                "run_id": run_id,
                "status": status,
                "payload": json.dumps(payload),
            },
        )

    async def append_outbox(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_agent_queue_outbox (
                    tenant_id,
                    agent_run_id,
                    run_id,
                    event_type,
                    payload
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:agent_run_id AS uuid),
                    CAST(:run_id AS uuid),
                    :event_type,
                    CAST(:payload AS jsonb)
                )
                """
            ),
            {
                **self.tenant_bindings,
                "agent_run_id": agent_run_id,
                "run_id": run_id,
                "event_type": event_type,
                "payload": json.dumps(payload),
            },
        )

    async def append_queue_outbox(
        self,
        *,
        tenant_id: str,
        agent_run_id: str,
        run_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_agent_queue_outbox (
                    tenant_id,
                    agent_run_id,
                    run_id,
                    event_type,
                    payload
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:agent_run_id AS uuid),
                    CAST(:run_id AS uuid),
                    :event_type,
                    CAST(:payload AS jsonb)
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "agent_run_id": agent_run_id,
                "run_id": run_id,
                "event_type": event_type,
                "payload": json.dumps(payload),
            },
        )

    async def create_pause(
        self,
        *,
        run_id: str,
        step_id: Optional[str],
        pause_reason: str,
        requested_input_schema: dict[str, Any],
        resume_token_hash: str,
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_run_pause (
                    run_id,
                    step_id,
                    pause_reason,
                    requested_input_schema,
                    resume_token_hash,
                    expires_at
                )
                VALUES (
                    CAST(:run_id AS uuid),
                    CAST(:step_id AS uuid),
                    :pause_reason,
                    CAST(:requested_input_schema AS jsonb),
                    :resume_token_hash,
                    now() + interval '1 day'
                )
                """
            ),
            {
                "run_id": run_id,
                "step_id": step_id,
                "pause_reason": pause_reason,
                "requested_input_schema": json.dumps(requested_input_schema),
                "resume_token_hash": resume_token_hash,
            },
        )

    async def resume_token_exists(self, run_id: str, resume_token_hash: str) -> bool:
        result = await self.session.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM ai_run_pause
                    WHERE run_id = CAST(:run_id AS uuid)
                      AND resumed_at IS NULL
                      AND resume_token_hash = :resume_token_hash
                      AND (expires_at IS NULL OR expires_at > now())
                )
                """
            ),
            {"run_id": run_id, "resume_token_hash": resume_token_hash},
        )
        return bool(result.scalar_one_or_none())

    async def resolve_pause(self, run_id: str) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_run_pause
                SET resumed_at = now()
                WHERE run_id = CAST(:run_id AS uuid)
                  AND resumed_at IS NULL
                """
            ),
            {"run_id": run_id},
        )

    async def mark_waiting_approval(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        pending_action: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_run
                SET status = 'waiting_approval',
                    updated_at = now()
                WHERE id = CAST(:run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "run_id": run_id},
        )
        await self.session.execute(
            text(
                """
                UPDATE ai_agent_run
                SET status = 'waiting_approval',
                    pending_action = CAST(:pending_action AS jsonb),
                    updated_at = now()
                WHERE id = CAST(:agent_run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {
                **self.tenant_bindings,
                "agent_run_id": agent_run_id,
                "pending_action": json.dumps(pending_action),
            },
        )
        await self.upsert_queue_state(
            agent_run_id=agent_run_id,
            run_id=run_id,
            status="waiting_approval",
            payload={"status_reason": "approval_required"},
        )

    async def mark_resume_requested(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        approved: bool,
        has_resume_token: bool,
    ) -> None:
        await self.upsert_queue_state(
            agent_run_id=agent_run_id,
            run_id=run_id,
            status="requeue_requested",
            payload={
                "status_reason": "resume_requested",
                "approved": approved,
                "has_resume_token": has_resume_token,
            },
        )
        await self.append_outbox(
            agent_run_id=agent_run_id,
            run_id=run_id,
            event_type="agent.run.resume_requested",
            payload={"approved": approved, "has_resume_token": has_resume_token},
        )

    async def mark_resume_approved(
        self,
        *,
        agent_run_id: str,
        run_id: str,
    ) -> None:
        await self.upsert_queue_state(
            agent_run_id=agent_run_id,
            run_id=run_id,
            status="running",
            payload={"status_reason": "resume_approved"},
        )

    async def mark_paused(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        final_answer: str,
        reason: str,
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_run
                SET status = 'paused',
                    updated_at = now()
                WHERE id = CAST(:run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "run_id": run_id},
        )
        await self.session.execute(
            text(
                """
                UPDATE ai_agent_run
                SET status = 'paused',
                    output = jsonb_build_object(
                        'final_answer',
                        CAST(:final_answer AS text),
                        'reason',
                        CAST(:reason AS text)
                    ),
                    final_answer = :final_answer,
                    pending_action = '{}'::jsonb,
                    updated_at = now()
                WHERE id = CAST(:agent_run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {
                **self.tenant_bindings,
                "agent_run_id": agent_run_id,
                "final_answer": final_answer,
                "reason": reason,
            },
        )
        await self.upsert_queue_state(
            agent_run_id=agent_run_id,
            run_id=run_id,
            status="paused",
            payload={"status_reason": reason},
        )

    async def finish_agent_run(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        final_answer: str,
        tenant_id: Optional[str] = None,
    ) -> None:
        tenant_bindings = (
            {"tenant_id": tenant_id} if tenant_id is not None else self.tenant_bindings
        )
        await self.session.execute(
            text(
                """
                UPDATE ai_run
                SET status = 'succeeded',
                    finished_at = now(),
                    updated_at = now()
                WHERE id = CAST(:run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {**tenant_bindings, "run_id": run_id},
        )
        await self.session.execute(
            text(
                """
                UPDATE ai_agent_run
                SET status = 'succeeded',
                    output = jsonb_build_object('final_answer', CAST(:final_answer AS text)),
                    final_answer = :final_answer,
                    pending_action = '{}'::jsonb,
                    finished_at = now(),
                    updated_at = now()
                WHERE id = CAST(:agent_run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {
                **tenant_bindings,
                "agent_run_id": agent_run_id,
                "final_answer": final_answer,
            },
        )
        await self.upsert_queue_state(
            agent_run_id=agent_run_id,
            run_id=run_id,
            status="succeeded",
            payload={"status_reason": "final_answer"},
            tenant_id=tenant_id,
        )

    async def reject_agent_run(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        final_answer: str,
    ) -> None:
        await self.finish_agent_run(
            agent_run_id=agent_run_id,
            run_id=run_id,
            final_answer=final_answer,
        )

    async def cancel_provider_call_leases(self, run_id: str, reason: str) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_provider_call_lease
                SET status = 'cancelled',
                    cancel_requested_at = COALESCE(cancel_requested_at, now()),
                    completed_at = now(),
                    error_message = COALESCE(error_message, :reason),
                    updated_at = now()
                WHERE run_id = CAST(:run_id AS uuid)
                  AND status IN ('active', 'cancelling')
                """
            ),
            {"run_id": run_id, "reason": reason},
        )

    async def create_provider_call_lease(
        self,
        *,
        tenant_id: str,
        run_id: str,
        agent_run_id: Optional[str],
        step_id: Optional[str],
        model_profile_id: Optional[str],
        provider_type: str,
        metadata: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_provider_call_lease (
                    tenant_id,
                    run_id,
                    agent_run_id,
                    step_id,
                    model_profile_id,
                    provider_type,
                    lease_owner,
                    status,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:run_id AS uuid),
                    CAST(:agent_run_id AS uuid),
                    CAST(:step_id AS uuid),
                    CAST(:model_profile_id AS uuid),
                    :provider_type,
                    'agent-runtime-sync',
                    'active',
                    CAST(:metadata AS jsonb)
                )
                RETURNING id::text
                """
            ),
            {
                "tenant_id": tenant_id,
                "run_id": run_id,
                "agent_run_id": agent_run_id,
                "step_id": step_id,
                "model_profile_id": model_profile_id,
                "provider_type": provider_type,
                "metadata": json.dumps(metadata),
            },
        )
        lease_id = result.scalar_one_or_none()
        if lease_id is None:
            raise ValueError("create_provider_call_lease did not return an id")
        return str(lease_id)

    async def heartbeat_provider_call_lease(self, lease_id: str) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_provider_call_lease
                SET heartbeat_at = now(),
                    expires_at = now() + interval '5 minutes',
                    updated_at = now()
                WHERE id = CAST(:lease_id AS uuid)
                  AND status = 'active'
                """
            ),
            {"lease_id": lease_id},
        )

    async def finish_provider_call_lease(
        self,
        *,
        lease_id: str,
        status: str,
        error_message: Optional[str],
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_provider_call_lease
                SET status = :status,
                    error_message = :error_message,
                    completed_at = CASE
                        WHEN :status IN ('completed', 'failed', 'cancelled') THEN now()
                        ELSE completed_at
                    END,
                    updated_at = now()
                WHERE id = CAST(:lease_id AS uuid)
                """
            ),
            {"lease_id": lease_id, "status": status, "error_message": error_message},
        )

    async def cancel_agent_run_records(self, agent_run_id: str, run_id: str) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_run
                SET status = 'cancelled',
                    finished_at = now(),
                    updated_at = now()
                WHERE id = CAST(:run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "run_id": run_id},
        )
        await self.session.execute(
            text(
                """
                UPDATE ai_agent_run
                SET status = 'cancelled',
                    final_answer = 'Run cancelled before additional side effects.',
                    finished_at = now(),
                    updated_at = now()
                WHERE id = CAST(:agent_run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "agent_run_id": agent_run_id},
        )

    async def record_agent_cancel_requested(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        reason: str,
    ) -> None:
        await self.upsert_queue_state(
            agent_run_id=agent_run_id,
            run_id=run_id,
            status="cancelled",
            payload={"status_reason": reason},
        )
        await self.append_outbox(
            agent_run_id=agent_run_id,
            run_id=run_id,
            event_type="agent.run.cancelled",
            payload={"reason": reason},
        )

    async def fail_agent_run_records(
        self,
        *,
        agent_run_id: str,
        run_id: str,
        error_message: str,
        tenant_id: Optional[str] = None,
    ) -> None:
        tenant_bindings = (
            {"tenant_id": tenant_id} if tenant_id is not None else self.tenant_bindings
        )
        await self.session.execute(
            text(
                """
                UPDATE ai_run
                SET status = 'failed',
                    finished_at = now(),
                    updated_at = now()
                WHERE id = CAST(:run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {**tenant_bindings, "run_id": run_id},
        )
        await self.session.execute(
            text(
                """
                UPDATE ai_agent_run
                SET status = 'failed',
                    output = jsonb_build_object('error', CAST(:error_message AS text)),
                    final_answer = :error_message,
                    pending_action = '{}'::jsonb,
                    finished_at = now(),
                    updated_at = now()
                WHERE id = CAST(:agent_run_id AS uuid)
                  AND tenant_id = CAST(:tenant_id AS uuid)
                """
            ),
            {
                **tenant_bindings,
                "agent_run_id": agent_run_id,
                "error_message": error_message,
            },
        )

    async def claim_agent_queue_runs(
        self,
        *,
        queue: str,
        worker_id: str,
        batch_size: int,
    ) -> list[AgentQueueRun]:
        result = await self.session.execute(
            text(
                f"""
                WITH candidates AS (
                    SELECT id
                    FROM ai_agent_run_queue
                    WHERE queue = :queue
                      AND status IN ('queued', 'requeue_requested')
                      AND run_after <= now()
                      AND attempt_count < max_attempts
                    ORDER BY priority DESC, created_at ASC
                    LIMIT :batch_size
                    FOR UPDATE SKIP LOCKED
                )
                UPDATE ai_agent_run_queue queue
                SET status = 'claimed',
                    locked_by = :worker_id,
                    locked_at = now(),
                    heartbeat_at = now(),
                    attempt_count = attempt_count + 1,
                    payload = payload || jsonb_build_object(
                        'worker_id', CAST(:worker_id AS text),
                        'claimed_at', now()
                    ),
                    updated_at = now()
                FROM candidates
                WHERE queue.id = candidates.id
                RETURNING {AGENT_QUEUE_RUN_SELECT_SQL}
                """
            ),
            {
                "queue": queue,
                "worker_id": worker_id,
                "batch_size": max(1, min(batch_size, 100)),
            },
        )
        return [_queue_run_from_row(row) for row in result.mappings().all()]

    async def heartbeat_agent_queue_run(
        self,
        *,
        queue_id: str,
        worker_id: str,
    ) -> Optional[AgentQueueRun]:
        result = await self.session.execute(
            text(
                f"""
                UPDATE ai_agent_run_queue
                SET heartbeat_at = now(),
                    payload = payload || jsonb_build_object(
                        'heartbeat_worker_id', CAST(:worker_id AS text)
                    ),
                    updated_at = now()
                WHERE id = CAST(:queue_id AS uuid)
                  AND locked_by = :worker_id
                  AND status IN ('claimed', 'running')
                RETURNING {AGENT_QUEUE_RUN_SELECT_SQL}
                """
            ),
            {"queue_id": queue_id, "worker_id": worker_id},
        )
        row = result.mappings().first()
        return _queue_run_from_row(row) if row is not None else None

    async def complete_agent_queue_run(
        self,
        *,
        queue_id: str,
        worker_id: str,
        payload: dict[str, Any],
    ) -> Optional[AgentQueueRun]:
        result = await self.session.execute(
            text(
                f"""
                UPDATE ai_agent_run_queue
                SET status = 'succeeded',
                    payload = ai_agent_run_queue.payload || CAST(:payload AS jsonb),
                    completed_at = now(),
                    heartbeat_at = now(),
                    updated_at = now()
                WHERE id = CAST(:queue_id AS uuid)
                  AND locked_by = :worker_id
                  AND status IN ('claimed', 'running')
                RETURNING {AGENT_QUEUE_RUN_SELECT_SQL}
                """
            ),
            {"queue_id": queue_id, "worker_id": worker_id, "payload": json.dumps(payload)},
        )
        row = result.mappings().first()
        return _queue_run_from_row(row) if row is not None else None

    async def fail_agent_queue_run(
        self,
        *,
        queue_id: str,
        worker_id: str,
        error_message: str,
        retry_after_seconds: int,
        payload: dict[str, Any],
    ) -> Optional[AgentQueueRun]:
        result = await self.session.execute(
            text(
                f"""
                UPDATE ai_agent_run_queue
                SET status = CASE
                        WHEN attempt_count < max_attempts THEN 'queued'
                        ELSE 'failed'
                    END,
                    locked_by = CASE
                        WHEN attempt_count < max_attempts THEN NULL
                        ELSE locked_by
                    END,
                    locked_at = CASE
                        WHEN attempt_count < max_attempts THEN NULL
                        ELSE locked_at
                    END,
                    run_after = CASE
                        WHEN attempt_count < max_attempts
                        THEN now() + CAST(:retry_after_seconds AS integer) * interval '1 second'
                        ELSE run_after
                    END,
                    error_message = :error_message,
                    payload = ai_agent_run_queue.payload || CAST(:payload AS jsonb),
                    completed_at = CASE
                        WHEN attempt_count < max_attempts THEN NULL
                        ELSE now()
                    END,
                    updated_at = now()
                WHERE id = CAST(:queue_id AS uuid)
                  AND locked_by = :worker_id
                  AND status IN ('claimed', 'running')
                RETURNING {AGENT_QUEUE_RUN_SELECT_SQL}
                """
            ),
            {
                "queue_id": queue_id,
                "worker_id": worker_id,
                "error_message": error_message,
                "retry_after_seconds": max(0, min(retry_after_seconds, 3600)),
                "payload": json.dumps(payload),
            },
        )
        row = result.mappings().first()
        return _queue_run_from_row(row) if row is not None else None

    async def cancel_agent_queue_run(
        self,
        *,
        queue_id: str,
        worker_id: str,
        reason: str,
    ) -> Optional[AgentQueueRun]:
        result = await self.session.execute(
            text(
                f"""
                UPDATE ai_agent_run_queue
                SET status = 'cancelled',
                    error_message = COALESCE(error_message, :reason),
                    completed_at = now(),
                    heartbeat_at = now(),
                    updated_at = now()
                WHERE id = CAST(:queue_id AS uuid)
                  AND locked_by = :worker_id
                  AND status IN ('claimed', 'running', 'queued', 'requeue_requested')
                RETURNING {AGENT_QUEUE_RUN_SELECT_SQL}
                """
            ),
            {"queue_id": queue_id, "worker_id": worker_id, "reason": reason},
        )
        row = result.mappings().first()
        return _queue_run_from_row(row) if row is not None else None

    async def recover_stale_agent_queue_runs(
        self,
        *,
        queue: str,
        stale_after_seconds: int,
    ) -> list[AgentQueueRun]:
        result = await self.session.execute(
            text(
                f"""
                UPDATE ai_agent_run_queue
                SET status = 'queued',
                    locked_by = NULL,
                    locked_at = NULL,
                    run_after = now(),
                    payload = payload || jsonb_build_object(
                        'recovered_stale_lease', true,
                        'recovered_at', now()
                    ),
                    updated_at = now()
                WHERE queue = :queue
                  AND status IN ('claimed', 'running')
                  AND heartbeat_at < now()
                    - CAST(:stale_after_seconds AS integer) * interval '1 second'
                  AND attempt_count < max_attempts
                RETURNING {AGENT_QUEUE_RUN_SELECT_SQL}
                """
            ),
            {
                "queue": queue,
                "stale_after_seconds": max(1, min(stale_after_seconds, 86_400)),
            },
        )
        return [_queue_run_from_row(row) for row in result.mappings().all()]

    async def list_provider_call_leases(self) -> list[ProviderCallLeaseSummary]:
        result = await self.session.execute(
            text(
                f"""
                {PROVIDER_CALL_LEASE_SUMMARY_SQL}
                ORDER BY
                    CASE status
                        WHEN 'active' THEN 0
                        WHEN 'cancelling' THEN 1
                        WHEN 'failed' THEN 2
                        ELSE 3
                    END,
                    updated_at DESC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        return [_lease_from_row(row) for row in result.mappings().all()]

    async def expire_stale_provider_call_leases(self) -> int:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_provider_call_lease
                SET status = 'failed',
                    completed_at = now(),
                    error_message = COALESCE(error_message, 'provider call lease expired'),
                    metadata = metadata || jsonb_build_object(
                        'lease_control',
                        jsonb_build_object('action', 'expire_stale', 'source', 'admin_api')
                    ),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND status IN ('active', 'cancelling')
                  AND expires_at < now()
                """
            ),
            self.tenant_bindings,
        )
        rowcount = getattr(result, "rowcount", 0)
        return int(rowcount if rowcount is not None and rowcount >= 0 else 0)

    async def request_provider_call_lease_cancel(self, lease_id: str) -> Optional[str]:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_provider_call_lease
                SET status = CASE
                        WHEN status IN ('completed', 'failed', 'cancelled') THEN status
                        ELSE 'cancelling'
                    END,
                    cancel_requested_at = COALESCE(cancel_requested_at, now()),
                    error_message = COALESCE(error_message, 'provider call cancellation requested'),
                    metadata = metadata || jsonb_build_object(
                        'native_cancel',
                        jsonb_build_object(
                            'requested', true,
                            'supported', false,
                            'evidence',
                            'provider native cancel is not configured for this local runtime'
                        )
                    ),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:lease_id AS uuid)
                RETURNING id::text
                """
            ),
            {**self.tenant_bindings, "lease_id": lease_id},
        )
        lease_id_value = result.scalar_one_or_none()
        return str(lease_id_value) if lease_id_value is not None else None

    async def provider_call_lease_by_id(
        self,
        lease_id: str,
    ) -> Optional[ProviderCallLeaseSummary]:
        result = await self.session.execute(
            text(
                f"""
                {PROVIDER_CALL_LEASE_SUMMARY_SQL}
                  AND id = CAST(:lease_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "lease_id": lease_id},
        )
        row = result.mappings().first()
        return _lease_from_row(row) if row is not None else None


def _lease_from_row(row: Mapping[str, Any]) -> ProviderCallLeaseSummary:
    return ProviderCallLeaseSummary(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        run_id=str(row["run_id"]),
        agent_run_id=_optional_str(row.get("agent_run_id")),
        step_id=_optional_str(row.get("step_id")),
        model_profile_id=_optional_str(row.get("model_profile_id")),
        provider_type=str(row["provider_type"]),
        provider_request_id=_optional_str(row.get("provider_request_id")),
        lease_owner=str(row["lease_owner"]),
        status=str(row["status"]),
        heartbeat_at=str(row["heartbeat_at"]),
        expires_at=str(row["expires_at"]),
        cancel_requested_at=_optional_str(row.get("cancel_requested_at")),
        completed_at=_optional_str(row.get("completed_at")),
        error_message=_optional_str(row.get("error_message")),
        metadata=json_object(row.get("metadata")),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _agent_from_row(row: Mapping[str, Any]) -> AgentSummary:
    return AgentSummary(
        id=str(row["id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        description=_optional_str(row.get("description")),
        system_prompt=str(row["system_prompt"]),
        enabled=bool(row["enabled"]),
        memory_policy=json_object(row.get("memory_policy")),
        budget_policy=json_object(row.get("budget_policy")),
        model_route_policy=json_object(row.get("model_route_policy")),
        tool_count=int(row["tool_count"]),
        skill_count=int(row["skill_count"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _agent_run_from_row(row: Mapping[str, Any]) -> AgentRunSummary:
    return AgentRunSummary(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        agent_id=str(row["agent_id"]),
        run_id=str(row["run_id"]),
        status=str(row["status"]),
        intent=str(row["intent"]),
        input=json_object(row.get("input")),
        output=json_object(row.get("output")),
        current_step=int(row["current_step"]),
        final_answer=_optional_str(row.get("final_answer")),
        pending_action=json_object(row.get("pending_action")),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        finished_at=_optional_str(row.get("finished_at")),
    )


def _queue_run_from_row(row: Mapping[str, Any]) -> AgentQueueRun:
    return AgentQueueRun(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        agent_run_id=str(row["agent_run_id"]),
        run_id=str(row["run_id"]),
        queue=str(row["queue"]),
        status=str(row["status"]),
        priority=int(row["priority"]),
        attempt_count=int(row["attempt_count"]),
        max_attempts=int(row["max_attempts"]),
        locked_by=_optional_str(row.get("locked_by")),
        locked_at=_optional_str(row.get("locked_at")),
        heartbeat_at=_optional_str(row.get("heartbeat_at")),
        completed_at=_optional_str(row.get("completed_at")),
        error_message=_optional_str(row.get("error_message")),
        payload=json_object(row.get("payload")),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _approval_queue_item_from_row(row: Mapping[str, Any]) -> ApprovalQueueItem:
    return ApprovalQueueItem(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        agent_id=str(row["agent_id"]),
        agent_code=str(row["agent_code"]),
        agent_name=str(row["agent_name"]),
        run_id=str(row["run_id"]),
        agent_run_id=str(row["agent_run_id"]),
        status=str(row["status"]),
        intent=str(row["intent"]),
        pending_action=json_object(row.get("pending_action")),
        pause_id=_optional_str(row.get("pause_id")),
        step_id=_optional_str(row.get("step_id")),
        pause_reason=_optional_str(row.get("pause_reason")),
        requested_input_schema=json_object(row.get("requested_input_schema")),
        expires_at=_optional_str(row.get("expires_at")),
        requested_at=str(row["requested_at"]),
        updated_at=str(row["updated_at"]),
    )


def _trace_event_from_row(row: Mapping[str, Any]) -> AgentTraceEvent:
    return AgentTraceEvent(
        id=str(row["id"]),
        agent_run_id=str(row["agent_run_id"]),
        run_id=str(row["run_id"]),
        step_id=_optional_str(row.get("step_id")),
        sequence_no=int(row["sequence_no"]),
        event_type=str(row["event_type"]),
        payload=json_object(row.get("payload")),
        created_at=str(row["created_at"]),
    )


def _optional_str(value: object) -> Optional[str]:
    return str(value) if value is not None else None
