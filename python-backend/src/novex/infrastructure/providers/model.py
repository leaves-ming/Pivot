from __future__ import annotations

from typing import Protocol

from pivot.domain.model import ModelHealth, ModelProfileRef, ModelRequest, ModelResponse, ModelUsage


class ModelProviderAdapter(Protocol):
    async def invoke(self, profile: ModelProfileRef, request: ModelRequest) -> ModelResponse: ...

    async def health_check(self, profile: ModelProfileRef) -> ModelHealth: ...


class DeterministicModelProviderAdapter:
    async def invoke(self, profile: ModelProfileRef, request: ModelRequest) -> ModelResponse:
        if request.kind == "Embedding":
            texts = request.input.get("Embeddings", {}).get("texts", [])
            vectors = [_vector_for_text(str(text), dimension=8) for text in texts]
            return ModelResponse(
                profile=profile,
                status="Succeeded",
                output={"Embeddings": {"vectors": vectors}},
                usage=ModelUsage(
                    input_units=sum(len(str(text)) for text in texts),
                    output_units=len(texts),
                    estimated_cost=0.0,
                ),
                latency_ms=1,
            )

        if request.kind == "Rerank":
            payload = request.input.get("Rerank", {})
            query = str(payload.get("query", ""))
            documents = [str(document) for document in payload.get("documents", [])]
            return ModelResponse(
                profile=profile,
                status="Succeeded",
                output={
                    "Rerank": {"scores": [_rerank_score(query, document) for document in documents]}
                },
                usage=ModelUsage(
                    input_units=len(query) + sum(len(document) for document in documents),
                    output_units=len(documents),
                    estimated_cost=0.0,
                ),
                latency_ms=1,
            )

        return ModelResponse(
            profile=profile,
            status="Succeeded",
            output={"Text": {"text": "Demo model response from routed profile."}},
            usage=ModelUsage(input_units=128, output_units=64, estimated_cost=0.0),
            latency_ms=12,
        )

    async def health_check(self, profile: ModelProfileRef) -> ModelHealth:
        if profile.provider_type == "openai-compatible":
            return ModelHealth(
                profile=profile,
                status="Unknown",
                latency_ms=None,
                message="OpenAI-compatible adapter skeleton is not wired to an HTTP client yet",
            )
        return ModelHealth(
            profile=profile,
            status="Healthy",
            latency_ms=1,
            message=f"{profile.provider_type} provider healthy",
        )


def _vector_for_text(text: str, *, dimension: int) -> list[float]:
    source = text.encode("utf-8") or b"\x00"
    return [
        ((source[index % len(source)] + (index % 31)) % 255) / 255 for index in range(dimension)
    ]


def _rerank_score(query: str, document: str) -> float:
    query_terms = {term for term in query.lower().split() if term}
    if not query_terms:
        return 0.0
    document_terms = {term for term in document.lower().split() if term}
    return len(query_terms & document_terms) / len(query_terms)
