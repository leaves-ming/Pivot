import { apiRequest } from "./client";
import type {
  CreateKnowledgeDatasetRequest,
  KnowledgeDataset,
  KnowledgeDocument,
  KnowledgeUploadResponse,
  RetrievalResponse,
  RetrievalTestRequest,
  VectorCollection
} from "../types/knowledge";

export function listKnowledgeDatasets() {
  return apiRequest<KnowledgeDataset[]>("/api/admin/knowledge/datasets");
}

export function createKnowledgeDataset(request: CreateKnowledgeDatasetRequest) {
  return apiRequest<KnowledgeDataset>("/api/admin/knowledge/datasets", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function deleteKnowledgeDataset(datasetId: string) {
  return apiRequest<KnowledgeDataset>(`/api/admin/knowledge/datasets/${datasetId}`, {
    method: "DELETE"
  });
}

export function listKnowledgeDocuments(datasetId: string) {
  return apiRequest<KnowledgeDocument[]>(`/api/admin/knowledge/datasets/${datasetId}/documents`);
}

export function uploadKnowledgeDocument(form: FormData) {
  return apiRequest<KnowledgeUploadResponse>("/api/admin/knowledge/upload", {
    method: "POST",
    body: form
  });
}

export function deleteKnowledgeDocument(documentId: string) {
  return apiRequest<KnowledgeDocument>(`/api/admin/knowledge/documents/${documentId}`, {
    method: "DELETE"
  });
}

export function listKnowledgeVectorCollections() {
  return apiRequest<VectorCollection[]>("/api/admin/knowledge/vector-collections");
}

export function runKnowledgeRetrievalTest(request: RetrievalTestRequest) {
  return apiRequest<RetrievalResponse>("/api/admin/knowledge/retrieval-test", {
    method: "POST",
    body: JSON.stringify(request)
  });
}
