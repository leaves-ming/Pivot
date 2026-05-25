from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.api.errors import ApiError
from pivot.application.audit import AuditApplicationService
from pivot.application.knowledge import KnowledgeApplicationService
from pivot.application.permission import PermissionApplicationService
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.domain.knowledge import (
    CreateConversationRequest,
    CreateDatasetRequest,
    CreateDocumentRequest,
    RagAskRequest,
    RagFeedbackRequest,
    RetrievalTestRequest,
    UpdateDatasetRequest,
    UploadDocumentRequest,
)
from pivot.domain.permission import ResourcePermissionRequest
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.knowledge import KnowledgeRepository
from pivot.infrastructure.repositories.permission import PermissionRepository

router = APIRouter()


@router.get("/api/admin/knowledge/datasets")
async def admin_datasets(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    datasets = await service.list_datasets(context.user_id)
    return api_envelope([dataset.model_dump() for dataset in datasets])


@router.post("/api/admin/knowledge/datasets")
async def admin_create_dataset(
    request: Request,
    create_request: CreateDatasetRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    dataset = await service.create_dataset(context.user_id, create_request)
    await _record_audit(
        request,
        session,
        context,
        action="ai.dataset.create",
        resource_type="ai_dataset",
        resource_id=dataset.id,
    )
    return api_envelope(dataset.model_dump())


@router.patch("/api/admin/knowledge/datasets/{dataset_id}")
async def admin_update_dataset(
    request: Request,
    dataset_id: str,
    update_request: UpdateDatasetRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    await _require_dataset_acl(session, context, dataset_id, "manage")
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    dataset = await service.update_dataset(dataset_id, update_request)
    await _record_audit(
        request,
        session,
        context,
        action="ai.dataset.update",
        resource_type="ai_dataset",
        resource_id=dataset.id,
    )
    return api_envelope(dataset.model_dump())


@router.delete("/api/admin/knowledge/datasets/{dataset_id}")
async def admin_delete_dataset(
    request: Request,
    dataset_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    await _require_dataset_acl(session, context, dataset_id, "manage")
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    dataset = await service.delete_dataset(dataset_id)
    await _record_audit(
        request,
        session,
        context,
        action="ai.dataset.delete",
        resource_type="ai_dataset",
        resource_id=dataset.id,
    )
    return api_envelope(dataset.model_dump())


@router.get("/api/admin/knowledge/datasets/{dataset_id}/acl")
async def admin_dataset_acl(
    dataset_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    await _require_dataset_acl(session, context, dataset_id, "read")
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    grants = await service.list_dataset_acl(dataset_id)
    return api_envelope([grant.model_dump() for grant in grants])


@router.get("/api/admin/knowledge/datasets/{dataset_id}/documents")
async def admin_documents(
    dataset_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    await _require_dataset_acl(session, context, dataset_id, "read")
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    documents = await service.list_documents(dataset_id)
    return api_envelope([document.model_dump() for document in documents])


@router.post("/api/admin/knowledge/upload")
async def admin_upload_document(
    request: Request,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
    dataset_id: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form()] = None,
    mime_type: Annotated[str | None, Form()] = None,
) -> dict[str, object]:
    normalized_dataset_id = dataset_id.strip()
    if not normalized_dataset_id:
        raise ApiError.bad_request("missing_dataset_id", "dataset_id is required")
    await _require_dataset_acl(session, context, normalized_dataset_id, "manage")
    content = await file.read()
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    settings = request.app.state.settings
    response = await service.upload_document(
        user_id=context.user_id,
        request=UploadDocumentRequest(
            dataset_id=normalized_dataset_id,
            filename=file.filename or "upload.bin",
            mime_type=mime_type or file.content_type,
            content=content,
            title=title,
        ),
        asset_store_dir=settings.asset_store_dir,
        max_upload_bytes=settings.max_upload_bytes,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.document.upload",
        resource_type="ai_document",
        resource_id=response.document.id,
    )
    return api_envelope(response.model_dump())


@router.post("/api/admin/knowledge/datasets/{dataset_id}/documents")
async def admin_create_document(
    request: Request,
    dataset_id: str,
    create_request: CreateDocumentRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    await _require_dataset_acl(session, context, dataset_id, "manage")
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    document = await service.create_document(context.user_id, dataset_id, create_request)
    await _record_audit(
        request,
        session,
        context,
        action="ai.document.create",
        resource_type="ai_document",
        resource_id=document.id,
    )
    return api_envelope(document.model_dump())


@router.get("/api/admin/knowledge/documents/{document_id}")
async def admin_document_status(
    document_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    document = await service.document_by_id(document_id)
    await _require_dataset_acl(session, context, document.dataset_id, "read")
    return api_envelope(document.model_dump())


@router.delete("/api/admin/knowledge/documents/{document_id}")
async def admin_delete_document(
    request: Request,
    document_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    current = await service.document_by_id(document_id)
    await _require_dataset_acl(session, context, current.dataset_id, "manage")
    document = await service.delete_document(document_id)
    await _record_audit(
        request,
        session,
        context,
        action="ai.document.delete",
        resource_type="ai_document",
        resource_id=document.id,
    )
    return api_envelope(document.model_dump())


@router.get("/api/admin/knowledge/parse-jobs/{parse_job_id}")
async def admin_parse_job_status(
    parse_job_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    parse_job = await service.parse_job_by_id(parse_job_id)
    dataset_id = await service.document_dataset_id(parse_job.document_id)
    await _require_dataset_acl(session, context, dataset_id, "read")
    return api_envelope(parse_job.model_dump())


@router.get("/api/admin/knowledge/vector-collections")
async def admin_vector_collections(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    statuses = await service.vector_collection_statuses()
    return api_envelope([status.model_dump() for status in statuses])


@router.post("/api/admin/knowledge/retrieval-test")
async def admin_retrieval_test(
    retrieval_request: RetrievalTestRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    response = await service.retrieval_test(
        user_id=context.user_id,
        role_codes=context.role_codes,
        request=retrieval_request,
    )
    return api_envelope(response.model_dump())


@router.post("/api/admin/knowledge/ask")
async def admin_knowledge_ask(
    ask_request: RagAskRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read", "training:ask")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    response = await service.ask(
        user_id=context.user_id,
        role_codes=context.role_codes,
        request=ask_request,
    )
    return api_envelope(response.model_dump())


@router.get("/api/admin/knowledge/conversations")
async def admin_conversations(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read", "training:ask")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    conversations = await service.list_conversations()
    return api_envelope([conversation.model_dump() for conversation in conversations])


@router.post("/api/admin/knowledge/conversations")
async def admin_create_conversation(
    create_request: CreateConversationRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read", "training:ask")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    conversation = await service.create_conversation(
        user_id=context.user_id,
        request=create_request,
    )
    return api_envelope(conversation.model_dump())


@router.get("/api/admin/knowledge/conversations/{conversation_id}/messages")
async def admin_conversation_messages(
    conversation_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read", "training:ask")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    messages = await service.conversation_messages(conversation_id)
    return api_envelope([message.model_dump() for message in messages])


@router.post("/api/admin/knowledge/rag-runs/{rag_run_id}/feedback")
async def admin_rag_feedback(
    request: Request,
    rag_run_id: str,
    feedback_request: RagFeedbackRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:knowledge:read", "training:ask")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
    feedback_type: str | None = Query(default=None, alias="type"),
) -> dict[str, object]:
    if feedback_request.feedback_type is None:
        feedback_request.feedback_type = feedback_type
    service = KnowledgeApplicationService(KnowledgeRepository(session, context.tenant_id))
    response = await service.record_rag_feedback(
        user_id=context.user_id,
        rag_run_id=rag_run_id,
        request=feedback_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.rag.feedback",
        resource_type="ai_rag_run",
        resource_id=response.rag_run_id,
        trace_id=response.trace_id,
    )
    return api_envelope(response.model_dump())


async def _require_dataset_acl(
    session: AsyncSession,
    context: TenantContext,
    dataset_id: str,
    permission: str,
) -> None:
    result = await PermissionApplicationService(
        PermissionRepository(session, context.tenant_id)
    ).check_resource(
        context.user_id,
        ResourcePermissionRequest(
            tenant_id=context.tenant_id,
            resource_type="ai_dataset",
            resource_id=dataset_id,
            permission=permission,
        ),
    )
    if not result.allowed:
        raise ApiError.permission_denied(result.reason or "resource_permission_not_granted")


async def _record_audit(
    request: Request,
    session: AsyncSession,
    context: TenantContext,
    *,
    action: str,
    resource_type: str,
    resource_id: str,
    trace_id: str | None = None,
) -> None:
    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=AuditOutcome.SUCCESS,
            request_id=getattr(request.state, "request_id", None),
            trace_id=trace_id,
        )
    )
