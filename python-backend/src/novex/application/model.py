from __future__ import annotations

from typing import cast

from pivot.api.context import TenantContext
from pivot.domain.model import (
    ModelHealth,
    ModelMockCallResponse,
    ModelProviderSummary,
    ModelRequest,
    ModelResponse,
    ModelRouteSummary,
    ModelTenantContext,
    ModelUsage,
    ResolvedModelProfile,
)
from pivot.infrastructure.providers.model import (
    DeterministicModelProviderAdapter,
    ModelProviderAdapter,
)
from pivot.infrastructure.repositories.model import ModelRepository


class ModelRouteNotFoundError(Exception):
    pass


class ModelApplicationService:
    def __init__(
        self,
        repository: ModelRepository,
        provider_adapter: ModelProviderAdapter | None = None,
    ) -> None:
        self.repository = repository
        self.provider_adapter = provider_adapter or DeterministicModelProviderAdapter()

    async def list_providers(self) -> list[ModelProviderSummary]:
        return await self.repository.list_providers()

    async def list_routes(self) -> list[ModelRouteSummary]:
        return await self.repository.list_routes()

    async def mock_call(self, context: TenantContext) -> ModelMockCallResponse:
        request = _mock_request(context)
        resolved = await self.resolve_model_profile(
            task=request.task,
            model_kind=_storage_model_kind(request.kind),
        )
        response = await self.provider_adapter.invoke(resolved.profile, request)
        response = _with_estimated_cost(response, resolved)
        model_usage_id = await self.repository.record_model_usage(
            profile=response.profile,
            task=request.task,
            input_units=response.usage.input_units,
            output_units=response.usage.output_units,
            estimated_cost=response.usage.estimated_cost,
            latency_ms=response.latency_ms,
        )
        usage_hook = await self.repository.run_mock_usage_flow(actor_user_id=context.user_id)
        return ModelMockCallResponse(
            request=request,
            response=response,
            model_usage_id=model_usage_id,
            usage_hook=usage_hook,
        )

    async def resolve_model_profile(self, *, task: str, model_kind: str) -> ResolvedModelProfile:
        profile = await self.repository.resolve_model_profile(task=task, model_kind=model_kind)
        if profile is None:
            raise ModelRouteNotFoundError()
        return profile

    async def route_health(self, *, task: str, model_kind: str) -> ModelHealth:
        profile = await self.resolve_model_profile(task=task, model_kind=model_kind)
        return await self.provider_adapter.health_check(profile.profile)


def _mock_request(context: TenantContext) -> ModelRequest:
    return ModelRequest(
        tenant=ModelTenantContext(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            roles=context.role_codes,
        ),
        task="rag.answer",
        kind="Llm",
        capabilities=["Streaming", "ToolCalling", "JsonMode"],
        input={
            "Messages": [
                {
                    "role": "User",
                    "content": "Summarize the demo training policy.",
                }
            ]
        },
    )


def _storage_model_kind(serialized_kind: str) -> str:
    mapping = {
        "Llm": "llm",
        "Embedding": "embedding",
        "Rerank": "rerank",
        "Vlm": "vlm",
        "Asr": "asr",
        "Tts": "tts",
    }
    return mapping.get(serialized_kind, serialized_kind.lower())


def _with_estimated_cost(
    response: ModelResponse,
    resolved: ResolvedModelProfile,
) -> ModelResponse:
    estimated = _estimate_cost(
        resolved.cost_spec,
        input_units=response.usage.input_units,
        output_units=response.usage.output_units,
    )
    return cast(
        ModelResponse,
        response.model_copy(
            update={
                "usage": ModelUsage(
                    input_units=response.usage.input_units,
                    output_units=response.usage.output_units,
                    estimated_cost=estimated,
                )
            }
        ),
    )


def _estimate_cost(
    cost_spec: dict[str, object],
    *,
    input_units: int,
    output_units: int,
) -> float | None:
    if not cost_spec:
        return None
    if cost_spec.get("unit") == "token":
        input_per_1k = _number(cost_spec.get("input_per_1k"))
        output_per_1k = _number(cost_spec.get("output_per_1k"))
        return (input_units / 1000 * input_per_1k) + (output_units / 1000 * output_per_1k)
    per_1k = cost_spec.get("per_1k")
    if per_1k is not None:
        return ((input_units + output_units) / 1000) * _number(per_1k)
    return None


def _number(value: object) -> float:
    if isinstance(value, (int, float, str)):
        return float(value)
    return 0.0
