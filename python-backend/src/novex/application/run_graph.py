from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from pivot.domain.run_graph import (
    CreateEvalCaptureRequest,
    CreateTraceReplayRequest,
    EvalCaptureSummary,
    RunEventRecord,
    RunGraph,
    RunSummary,
    TraceBundleDetail,
    TraceBundleSummary,
    TraceReplaySummary,
)
from pivot.infrastructure.repositories.run_graph import RunGraphRepository


class RunGraphNotFoundError(Exception):
    pass


class InvalidTraceRequestError(Exception):
    pass


class RunGraphApplicationService:
    def __init__(self, repository: RunGraphRepository) -> None:
        self.repository = repository

    async def list_runs(self) -> list[RunSummary]:
        return await self.repository.list_recent_runs()

    async def run_mock_graph_flow(self, user_id: str) -> RunGraph:
        trace_id = f"trace-{uuid4()}"
        run = await self.repository.create_run(
            user_id=user_id,
            run_type="rag",
            status="queued",
            trace_id=trace_id,
        )
        await self.repository.append_event(
            run_id=run.id,
            step_id=None,
            event_type="run_created",
            message="mock run graph created",
        )
        run = await self.repository.transition_run_status(
            run_id=run.id,
            from_status="queued",
            to_status="running",
        )
        step = await self.repository.append_step(
            run_id=run.id,
            parent_step_id=None,
            step_type="model_call",
            status="running",
        )
        await self.repository.append_event(
            run_id=run.id,
            step_id=step.id,
            event_type="step_started",
            message="model call step started",
        )
        step = await self.repository.finish_step(step.id, "succeeded")
        await self.repository.append_event(
            run_id=run.id,
            step_id=step.id,
            event_type="model_call_completed",
            message="model call completed",
        )
        run = await self.repository.transition_run_status(
            run_id=run.id,
            from_status="running",
            to_status="succeeded",
        )
        await self.repository.append_event(
            run_id=run.id,
            step_id=None,
            event_type="run_succeeded",
            message="mock run graph succeeded",
        )
        graph = await self.get_run_graph(run.id)
        if graph is None:
            raise RunGraphNotFoundError(run.id)
        return graph

    async def get_run_graph(self, run_id: str) -> Optional[RunGraph]:
        run = await self.repository.find_run(run_id)
        if run is None:
            return None
        steps = await self.repository.list_run_steps(run_id)
        events = await self.repository.list_run_events(run_id)
        return RunGraph(run=run, steps=steps, events=events)

    async def list_trace_bundles(self) -> list[TraceBundleSummary]:
        return await self.repository.list_trace_bundles()

    async def capture_trace_bundle(self, user_id: str, run_id: str) -> TraceBundleDetail:
        graph = await self.get_run_graph(run_id)
        if graph is None:
            raise RunGraphNotFoundError(run_id)
        summary = _trace_summary(graph)
        return await self.repository.upsert_trace_bundle(
            run_id=run_id,
            trace_id=graph.run.trace_id,
            summary=summary,
            graph=graph.model_dump(),
            user_id=user_id,
        )

    async def get_trace_bundle(self, bundle_id: str) -> TraceBundleDetail:
        bundle = await self.repository.get_trace_bundle(bundle_id)
        if bundle is None:
            raise RunGraphNotFoundError(bundle_id)
        return bundle

    async def create_trace_replay(
        self,
        *,
        user_id: str,
        bundle_id: str,
        request: CreateTraceReplayRequest,
    ) -> TraceReplaySummary:
        bundle = await self.get_trace_bundle(bundle_id)
        config = _object_or_empty(request.config, "config")
        result = {"message": "replay execution is queued for a future runtime worker"}
        return await self.repository.insert_trace_replay(
            bundle_id=bundle_id,
            source_run_id=bundle.run_id,
            config=config,
            result=result,
            user_id=user_id,
        )

    async def create_eval_capture(
        self,
        *,
        user_id: str,
        bundle_id: str,
        request: CreateEvalCaptureRequest,
    ) -> EvalCaptureSummary:
        bundle = await self.get_trace_bundle(bundle_id)
        await self._ensure_eval_capture_refs(
            eval_dataset_id=request.eval_dataset_id,
            eval_case_id=request.eval_case_id,
            eval_run_id=request.eval_run_id,
        )

        expected = _object_or_empty(request.expected, "expected")
        metadata = _object_or_empty(request.metadata, "metadata")
        capture_type = request.capture_type or "trace_replay"
        if not capture_type.strip():
            raise InvalidTraceRequestError("capture_type is required")

        input_payload = {
            "trace_bundle_id": bundle.id,
            "run_id": bundle.run_id,
            "trace_id": bundle.trace_id,
            "summary": bundle.summary,
        }
        return await self.repository.insert_eval_capture(
            bundle_id=bundle_id,
            eval_dataset_id=request.eval_dataset_id,
            eval_case_id=request.eval_case_id,
            eval_run_id=request.eval_run_id,
            capture_type=capture_type,
            input=input_payload,
            expected=expected,
            metadata=metadata,
            user_id=user_id,
        )

    async def _ensure_eval_capture_refs(
        self,
        *,
        eval_dataset_id: Optional[str],
        eval_case_id: Optional[str],
        eval_run_id: Optional[str],
    ) -> None:
        if eval_dataset_id is not None and not await self.repository.eval_dataset_exists(
            eval_dataset_id
        ):
            raise RunGraphNotFoundError(eval_dataset_id)
        if eval_case_id is not None and not await self.repository.eval_case_exists(
            eval_case_id,
            eval_dataset_id,
        ):
            raise RunGraphNotFoundError(eval_case_id)
        if eval_run_id is not None and not await self.repository.eval_run_exists(
            eval_run_id,
            eval_dataset_id,
        ):
            raise RunGraphNotFoundError(eval_run_id)


def _trace_summary(graph: RunGraph) -> dict[str, Any]:
    events = sorted(graph.events, key=lambda event: (event.sequence_no, event.id))
    event_types = _event_type_counts(events)
    return {
        "run_type": graph.run.run_type,
        "run_status": graph.run.status,
        "step_count": len(graph.steps),
        "event_count": len(events),
        "event_types": event_types,
    }


def _event_type_counts(events: list[RunEventRecord]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for event in events:
        counts[event.event_type] = counts.get(event.event_type, 0) + 1
    return {event_type: counts[event_type] for event_type in sorted(counts)}


def _object_or_empty(value: Any, field: str) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    raise InvalidTraceRequestError(f"{field} must be a JSON object")
