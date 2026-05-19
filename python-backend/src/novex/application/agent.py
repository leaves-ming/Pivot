from __future__ import annotations

import hashlib
from typing import Any, Mapping, cast
from uuid import uuid4

from pivot.domain.agent import (
    AgentBudget,
    AgentRunDetail,
    AgentRunSummary,
    AgentSummary,
    ApprovalQueueItem,
    ApprovalRequest,
    CancelAgentRunResponse,
    CancelProviderCallLeaseResponse,
    CreateAgentRunRequest,
    CreateAgentRunResponse,
    ExpireProviderCallLeasesResponse,
    IntentRoute,
    ProviderCallLeaseSummary,
    ResumeAgentRunRequest,
    ResumeAgentRunResponse,
)
from pivot.infrastructure.repositories.agent import AgentRepository

SENSITIVE_METADATA_KEYS = ("prompt", "secret", "api_key", "token", "authorization", "password")


class AgentNotFoundError(Exception):
    def __init__(self, resource: str) -> None:
        super().__init__(resource)
        self.resource = resource


class AgentInvalidRequestError(Exception):
    pass


class AgentApplicationService:
    def __init__(self, repository: AgentRepository) -> None:
        self.repository = repository

    async def list_agents(self) -> list[AgentSummary]:
        return await self.repository.list_agents()

    async def list_runs(self) -> list[AgentRunSummary]:
        return await self.repository.list_runs()

    async def list_approval_queue(self) -> list[ApprovalQueueItem]:
        return await self.repository.list_approval_queue()

    async def get_run_detail(self, agent_run_id: str) -> AgentRunDetail:
        run = await self.repository.find_run(agent_run_id)
        if run is None:
            raise AgentNotFoundError("agent run")
        trace = await self.repository.list_trace_events(agent_run_id)
        return AgentRunDetail(run=run, trace=trace)

    async def create_run(
        self,
        *,
        user_id: str,
        request: CreateAgentRunRequest,
    ) -> CreateAgentRunResponse:
        input_text = _required_text(request.input, "input")
        agent = await self._resolve_agent(request.agent_id)
        if not agent.enabled:
            raise AgentInvalidRequestError("agent is disabled")
        intent = _intent_route(input_text, request.intent, request.tool_code)
        budget = request.budget or AgentBudget()
        _validate_budget(budget)

        run_id = await self.repository.insert_run(
            user_id=user_id,
            budget_policy=budget.model_dump(),
            trace_id=f"trace-{uuid4()}",
        )
        agent_run_id = await self.repository.insert_agent_run(
            agent_id=agent.id,
            run_id=run_id,
            intent=intent.intent,
            input_text=input_text,
        )
        await self.repository.upsert_queue_state(
            agent_run_id=agent_run_id,
            run_id=run_id,
            status="running",
            payload={"runtime": "sync_compat", "intent": intent.intent, "source": "api_create_run"},
        )
        await self.repository.append_outbox(
            agent_run_id=agent_run_id,
            run_id=run_id,
            event_type="agent.run.started",
            payload={"runtime": "sync_compat", "intent": intent.intent},
        )
        await self.repository.append_trace(
            agent_run_id=agent_run_id,
            run_id=run_id,
            step_id=None,
            event_type="agent.intent_routed",
            payload={
                "intent": intent.intent,
                "confidence": intent.confidence,
                "reason": intent.reason,
            },
        )

        planner_step_id = await self.repository.append_step(
            run_id=run_id,
            step_type="model_call",
            input_payload={"task": "agent.planner"},
        )
        await self.repository.append_trace(
            agent_run_id=agent_run_id,
            run_id=run_id,
            step_id=planner_step_id,
            event_type="agent.model_call",
            payload={
                "task": "agent.planner",
                "model_boundary": "python-sync-compat",
                "status": "succeeded",
                "output": {"text": f"Planned {intent.intent} action."},
            },
        )
        await self.repository.finish_step(
            step_id=planner_step_id,
            status="succeeded",
            output={"planner": {"text": "sync compatibility planner"}},
        )

        if intent.intent == "human_handoff":
            final_answer = _final_answer(intent.intent, input_text, None)
            await self.repository.mark_paused(
                agent_run_id=agent_run_id,
                run_id=run_id,
                final_answer=final_answer,
                reason="human_handoff",
            )
            await self.repository.append_outbox(
                agent_run_id=agent_run_id,
                run_id=run_id,
                event_type="agent.run.paused",
                payload={"reason": "human_handoff"},
            )
            await self.repository.append_trace(
                agent_run_id=agent_run_id,
                run_id=run_id,
                step_id=None,
                event_type="agent.human_handoff",
                payload={"reason": "human_handoff", "content": final_answer},
            )
            return CreateAgentRunResponse(
                detail=await self.get_run_detail(agent_run_id),
                intent=intent,
                tool_response=None,
                approval_request=None,
            )

        tool_response: dict[str, Any] | None = None
        approval_request: ApprovalRequest | None = None
        tool_code = (
            _default_tool_for_intent(intent.intent)
            if request.tool_code is None
            else request.tool_code
        )
        if tool_code:
            tool_input = request.tool_input or _default_tool_input(tool_code, input_text)
            tool_step_id = await self.repository.append_step(
                run_id=run_id,
                step_type=_step_type_for_tool(tool_code),
                input_payload={"tool_code": tool_code, "input": tool_input},
            )
            await self.repository.append_trace(
                agent_run_id=agent_run_id,
                run_id=run_id,
                step_id=tool_step_id,
                event_type="agent.tool_call",
                payload={"tool_code": tool_code, "tool_type": "sync_compat", "input": tool_input},
            )
            if _requires_approval(tool_code):
                resume_token = f"resume-{uuid4()}"
                await self.repository.create_pause(
                    run_id=run_id,
                    step_id=tool_step_id,
                    pause_reason="approval_required",
                    requested_input_schema=_approval_input_schema(),
                    resume_token_hash=_hash_token(resume_token),
                )
                await self.repository.finish_step(
                    step_id=tool_step_id,
                    status="waiting_approval",
                    output={"reason": "approval_required"},
                )
                await self.repository.mark_waiting_approval(
                    agent_run_id=agent_run_id,
                    run_id=run_id,
                    pending_action={
                        "tool_code": tool_code,
                        "tool_input": tool_input,
                        "step_id": tool_step_id,
                    },
                )
                await self.repository.append_trace(
                    agent_run_id=agent_run_id,
                    run_id=run_id,
                    step_id=tool_step_id,
                    event_type="agent.approval_requested",
                    payload={"tool_code": tool_code, "risk_level": _risk_level(tool_code)},
                )
                approval_request = ApprovalRequest(
                    run_id=run_id,
                    step_id=tool_step_id,
                    tool_code=tool_code,
                    tool_input=tool_input,
                    risk_level=_risk_level(tool_code),
                    resume_token=resume_token,
                )
            else:
                tool_response = _fake_tool_response(tool_code, tool_input)
                await self.repository.finish_step(
                    step_id=tool_step_id,
                    status="succeeded",
                    output=tool_response["output"],
                )
                await self.repository.append_trace(
                    agent_run_id=agent_run_id,
                    run_id=run_id,
                    step_id=tool_step_id,
                    event_type="agent.observation",
                    payload={"status": "succeeded", "output": tool_response["output"]},
                )

        if approval_request is None:
            final_answer = _final_answer(intent.intent, input_text, tool_response)
            await self.repository.finish_agent_run(
                agent_run_id=agent_run_id,
                run_id=run_id,
                final_answer=final_answer,
            )
            await self.repository.append_trace(
                agent_run_id=agent_run_id,
                run_id=run_id,
                step_id=None,
                event_type="agent.final_answer",
                payload={"content": final_answer},
            )

        return CreateAgentRunResponse(
            detail=await self.get_run_detail(agent_run_id),
            intent=intent,
            tool_response=tool_response,
            approval_request=approval_request,
        )

    async def resume_run(
        self,
        *,
        user_id: str,
        agent_run_id: str,
        request: ResumeAgentRunRequest,
    ) -> ResumeAgentRunResponse:
        detail = await self.get_run_detail(agent_run_id)
        run = detail.run
        if run.status != "waiting_approval":
            raise AgentInvalidRequestError(f"agent run is not waiting approval: {run.status}")
        if request.resume_token is not None:
            valid = await self.repository.resume_token_exists(
                run.run_id,
                _hash_token(request.resume_token),
            )
            if not valid:
                raise AgentInvalidRequestError("resume token is invalid or expired")
        step_id = _pending_text(run.pending_action, "step_id")
        await self.repository.mark_resume_requested(
            agent_run_id=agent_run_id,
            run_id=run.run_id,
            approved=request.approved,
            has_resume_token=request.resume_token is not None,
        )
        await self.repository.resolve_pause(run.run_id)

        if not request.approved:
            final_answer = "The requested tool action was rejected and no side effect was executed."
            await self.repository.finish_step(
                step_id=step_id,
                status="failed",
                output={"approved": False, "note": request.note},
            )
            await self.repository.reject_agent_run(
                agent_run_id=agent_run_id,
                run_id=run.run_id,
                final_answer=final_answer,
            )
            await self.repository.append_trace(
                agent_run_id=agent_run_id,
                run_id=run.run_id,
                step_id=step_id,
                event_type="agent.observation",
                payload={"status": "rejected", "note": request.note},
            )
            await self.repository.append_trace(
                agent_run_id=agent_run_id,
                run_id=run.run_id,
                step_id=None,
                event_type="agent.final_answer",
                payload={"content": final_answer},
            )
            return ResumeAgentRunResponse(
                detail=await self.get_run_detail(agent_run_id),
                tool_response=None,
            )

        tool_code = _pending_text(run.pending_action, "tool_code")
        tool_input = _pending_object(run.pending_action, "tool_input")
        tool_response = _fake_tool_response(tool_code, tool_input, approved_by=user_id)
        await self.repository.mark_resume_approved(
            agent_run_id=agent_run_id,
            run_id=run.run_id,
        )
        await self.repository.finish_step(
            step_id=step_id,
            status="succeeded",
            output=tool_response["output"],
        )
        await self.repository.append_trace(
            agent_run_id=agent_run_id,
            run_id=run.run_id,
            step_id=step_id,
            event_type="agent.observation",
            payload={"status": "succeeded", "resumed": True, "output": tool_response["output"]},
        )
        final_answer = _final_answer(run.intent, "approved tool action", tool_response)
        await self.repository.finish_agent_run(
            agent_run_id=agent_run_id,
            run_id=run.run_id,
            final_answer=final_answer,
        )
        await self.repository.append_trace(
            agent_run_id=agent_run_id,
            run_id=run.run_id,
            step_id=None,
            event_type="agent.final_answer",
            payload={"content": final_answer},
        )
        return ResumeAgentRunResponse(
            detail=await self.get_run_detail(agent_run_id),
            tool_response=tool_response,
        )

    async def cancel_run(self, agent_run_id: str) -> CancelAgentRunResponse:
        detail = await self.get_run_detail(agent_run_id)
        run = detail.run
        if run.status in {"succeeded", "failed", "cancelled"}:
            raise AgentInvalidRequestError(f"agent run is already terminal: {run.status}")
        await self.repository.cancel_provider_call_leases(run.run_id, "agent run was cancelled")
        await self.repository.cancel_agent_run_records(agent_run_id, run.run_id)
        await self.repository.record_agent_cancel_requested(
            agent_run_id=agent_run_id,
            run_id=run.run_id,
            reason="requested_by_user",
        )
        await self.repository.append_trace(
            agent_run_id=agent_run_id,
            run_id=run.run_id,
            step_id=None,
            event_type="agent.cancelled",
            payload={"reason": "requested_by_user"},
        )
        return CancelAgentRunResponse(detail=await self.get_run_detail(agent_run_id))

    async def _resolve_agent(self, agent_id: str | None) -> AgentSummary:
        agents = await self.repository.list_agents()
        if agent_id is not None:
            for agent in agents:
                if agent.id == agent_id or agent.code == agent_id:
                    return agent
            raise AgentNotFoundError("agent")
        if not agents:
            raise AgentNotFoundError("agent")
        return agents[0]

    async def list_provider_call_leases(self) -> list[ProviderCallLeaseSummary]:
        leases = await self.repository.list_provider_call_leases()
        return [_sanitize_lease(lease) for lease in leases]

    async def expire_stale_provider_call_leases(self) -> ExpireProviderCallLeasesResponse:
        return ExpireProviderCallLeasesResponse(
            expired_count=await self.repository.expire_stale_provider_call_leases()
        )

    async def cancel_provider_call_lease(
        self,
        lease_id: str,
    ) -> CancelProviderCallLeaseResponse:
        updated_lease_id = await self.repository.request_provider_call_lease_cancel(lease_id)
        if updated_lease_id is None:
            raise AgentNotFoundError("provider call lease")
        lease = await self.repository.provider_call_lease_by_id(updated_lease_id)
        if lease is None:
            raise AgentNotFoundError("provider call lease")
        return CancelProviderCallLeaseResponse(lease=_sanitize_lease(lease))


def _required_text(value: str, field: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise AgentInvalidRequestError(f"{field} is required")
    return normalized


def _validate_budget(budget: AgentBudget) -> None:
    if budget.max_steps <= 0:
        raise AgentInvalidRequestError("agent budget does not allow any steps")
    if budget.max_tool_calls < 0:
        raise AgentInvalidRequestError("agent max_tool_calls must be non-negative")
    if budget.max_cost_cents == 0:
        raise AgentInvalidRequestError("agent max_cost_cents budget is exhausted")
    if budget.max_latency_ms == 0:
        raise AgentInvalidRequestError("agent max_latency_ms budget is exhausted")


def _intent_route(
    input_text: str,
    explicit_intent: str | None,
    tool_code: str | None,
) -> IntentRoute:
    if explicit_intent is not None:
        intent = _parse_intent(explicit_intent)
        return IntentRoute(intent=intent, confidence=1.0, reason="explicit request override")
    if tool_code is not None:
        return IntentRoute(intent="tool_call", confidence=0.95, reason="tool_code was provided")
    normalized = input_text.lower()
    if _contains_any(normalized, ("quiz", "test", "测验", "出题", "题目")):
        return IntentRoute(intent="quiz_generation", confidence=0.72, reason="quiz keyword matched")
    if _contains_any(normalized, ("github", "repo", "code", "file", "代码", "仓库")):
        return IntentRoute(
            intent="code_search",
            confidence=0.72,
            reason="code search keyword matched",
        )
    if _contains_any(normalized, ("handoff", "human", "人工", "转人工")):
        return IntentRoute(
            intent="human_handoff",
            confidence=0.72,
            reason="human handoff keyword matched",
        )
    if _contains_any(normalized, ("knowledge", "policy", "document", "引用", "资料", "知识库")):
        return IntentRoute(intent="rag", confidence=0.72, reason="knowledge keyword matched")
    return IntentRoute(intent="chat", confidence=0.72, reason="fallback chat route")


def _parse_intent(value: str) -> str:
    normalized = value.strip()
    if normalized not in {
        "chat",
        "rag",
        "tool_call",
        "quiz_generation",
        "code_search",
        "human_handoff",
    }:
        raise AgentInvalidRequestError(f"unsupported agent intent: {normalized}")
    return normalized


def _contains_any(value: str, needles: tuple[str, ...]) -> bool:
    return any(needle in value for needle in needles)


def _step_type_for_tool(tool_code: str) -> str:
    if tool_code == "knowledge_retrieval":
        return "retrieval"
    if tool_code == "mcp_registry_search":
        return "mcp_call"
    return "tool_call"


def _requires_approval(tool_code: str) -> bool:
    return tool_code in {
        "feishu_notify",
        "media_generate_image",
        "mcp_registry_search",
        "github_write_placeholder",
    }


def _risk_level(tool_code: str) -> str:
    if tool_code in {"github_write_placeholder", "feishu_notify", "media_generate_image"}:
        return "high"
    if tool_code == "mcp_registry_search":
        return "medium"
    return "low"


def _approval_input_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "required": ["approved"],
        "properties": {
            "approved": {"type": "boolean"},
            "note": {"type": "string"},
        },
    }


def _default_tool_input(tool_code: str, input_text: str) -> dict[str, Any]:
    if tool_code == "knowledge_retrieval":
        return {"query": input_text, "top_k": 5}
    if tool_code == "feishu_notify":
        return {"chat_id": "oc_pivot_training_demo", "message": input_text}
    if tool_code == "github_read_file":
        return {"repo": "pivot/ai-agent-foundation", "path": "README.md", "reference": "main"}
    return {"query": input_text}


def _default_tool_for_intent(intent: str) -> str | None:
    if intent == "rag":
        return "knowledge_retrieval"
    return None


def _fake_tool_response(
    tool_code: str,
    tool_input: dict[str, Any],
    approved_by: str | None = None,
) -> dict[str, Any]:
    output: dict[str, Any] = {
        "tool_code": tool_code,
        "input": tool_input,
        "result": f"{tool_code} executed by python sync compatibility runtime",
    }
    if approved_by is not None:
        output["approved_by"] = approved_by
    return {
        "tool_call": {
            "id": None,
            "tool_code": tool_code,
            "status": "succeeded",
            "cost": None,
        },
        "approval_required": False,
        "output": output,
    }


def _final_answer(
    intent: str,
    input_text: str,
    tool_response: dict[str, Any] | None,
) -> str:
    if tool_response is not None:
        output = tool_response.get("output", {})
        if intent in {"rag", "quiz_generation"}:
            return f"Found relevant knowledge context for `{input_text}`. Observation: {output}"
        if intent == "code_search":
            return f"Found repository context. Observation: {output}"
        if intent == "tool_call":
            return f"Tool action completed. Observation: {output}"
    if intent == "human_handoff":
        return "Human handoff is required; no automated side effect was executed."
    return f"Agent response for `{input_text}`."


def _pending_text(value: Mapping[str, Any], field: str) -> str:
    item = value.get(field)
    if isinstance(item, str) and item:
        return item
    raise AgentInvalidRequestError(f"pending action is missing {field}")


def _pending_object(value: Mapping[str, Any], field: str) -> dict[str, Any]:
    item = value.get(field)
    if isinstance(item, dict):
        return item
    raise AgentInvalidRequestError(f"pending action is missing {field}")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _sanitize_lease(lease: ProviderCallLeaseSummary) -> ProviderCallLeaseSummary:
    return cast(
        ProviderCallLeaseSummary,
        lease.model_copy(update={"metadata": _sanitize_metadata(lease.metadata)}),
    )


def _sanitize_metadata(value: object) -> object:
    if isinstance(value, Mapping):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            if _is_sensitive_key(str(key)):
                sanitized[str(key)] = "[redacted]"
            else:
                sanitized[str(key)] = _sanitize_metadata(item)
        return sanitized
    if isinstance(value, list):
        return [_sanitize_metadata(item) for item in value]
    return value


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(sensitive in normalized for sensitive in SENSITIVE_METADATA_KEYS)
