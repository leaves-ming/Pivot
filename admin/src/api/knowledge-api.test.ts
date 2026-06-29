import { afterEach, describe, expect, test, vi } from "vitest";
import {
  createKnowledgeDataset,
  deleteKnowledgeDataset,
  deleteKnowledgeDocument,
  listKnowledgeDatasets,
  listKnowledgeDocuments,
  listKnowledgeVectorCollections,
  runKnowledgeRetrievalTest,
  uploadKnowledgeDocument
} from "./knowledge";
import { expectCall, requestHeaders, stubApiResponse } from "./test-support";

describe("knowledge api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("uses dataset, document, vector, and retrieval routes", async () => {
    const fetchMock = stubApiResponse([]);

    await listKnowledgeDatasets();
    await createKnowledgeDataset({ name: "Policies", description: null, visibility: "tenant" });
    await deleteKnowledgeDataset("dataset-1");
    await listKnowledgeDocuments("dataset-1");
    await deleteKnowledgeDocument("document-1");
    await listKnowledgeVectorCollections();
    await runKnowledgeRetrievalTest({
      query: "policy",
      dataset_ids: ["dataset-1"],
      top_k: 5,
      rerank: true
    });

    expectCall(fetchMock, 1, "/api/admin/knowledge/datasets");
    expectCall(fetchMock, 2, "/api/admin/knowledge/datasets", { method: "POST" });
    expectCall(fetchMock, 3, "/api/admin/knowledge/datasets/dataset-1", { method: "DELETE" });
    expectCall(fetchMock, 4, "/api/admin/knowledge/datasets/dataset-1/documents");
    expectCall(fetchMock, 5, "/api/admin/knowledge/documents/document-1", { method: "DELETE" });
    expectCall(fetchMock, 6, "/api/admin/knowledge/vector-collections");
    expectCall(fetchMock, 7, "/api/admin/knowledge/retrieval-test", { method: "POST" });
  });

  test("keeps multipart upload content type unset", async () => {
    const fetchMock = stubApiResponse({ parse_job: { id: "job-1" } });

    await uploadKnowledgeDocument(new FormData());

    expectCall(fetchMock, 1, "/api/admin/knowledge/upload", { method: "POST" });
    expect(requestHeaders(fetchMock).get("content-type")).toBeNull();
  });
});
