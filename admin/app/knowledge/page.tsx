"use client";

import { Database, FileText, Layers3, Plus, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { AdminShell } from "../components/admin-shell";
import { errorMessage } from "../../src/api/client";
import {
  createKnowledgeDataset,
  deleteKnowledgeDataset,
  deleteKnowledgeDocument,
  listKnowledgeDatasets,
  listKnowledgeDocuments,
  listKnowledgeVectorCollections,
  runKnowledgeRetrievalTest,
  uploadKnowledgeDocument
} from "../../src/api/knowledge";
import type {
  KnowledgeDataset as Dataset,
  KnowledgeDocument as DocumentRecord,
  KnowledgeUploadResponse as UploadResponse,
  RetrievalResponse,
  VectorCollection
} from "../../src/types/knowledge";

export default function KnowledgePage() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [vectorCollections, setVectorCollections] = useState<VectorCollection[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [datasetName, setDatasetName] = useState("");
  const [datasetDescription, setDatasetDescription] = useState("");
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [retrievalQuery, setRetrievalQuery] = useState("");
  const [retrievalTopK, setRetrievalTopK] = useState(5);
  const [retrievalRerank, setRetrievalRerank] = useState(true);
  const [retrievalResult, setRetrievalResult] = useState<RetrievalResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedDataset = useMemo(
    () => datasets.find((dataset) => dataset.id === selectedDatasetId),
    [datasets, selectedDatasetId]
  );

  useEffect(() => {
    void refreshDatasets();
    void refreshVectorCollections();
  }, []);

  useEffect(() => {
    if (selectedDatasetId) {
      void refreshDocuments(selectedDatasetId);
    } else {
      setDocuments([]);
    }
  }, [selectedDatasetId]);

  async function refreshDatasets() {
    setBusy(true);
    setError(null);
    try {
      const nextDatasets = await listKnowledgeDatasets();
      setDatasets(nextDatasets);
      setSelectedDatasetId((current) => current || nextDatasets[0]?.id || "");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function refreshVectorCollections() {
    setError(null);
    try {
      const nextCollections = await listKnowledgeVectorCollections();
      setVectorCollections(nextCollections);
    } catch (requestError) {
      setError(errorMessage(requestError));
    }
  }

  async function refreshDocuments(datasetId = selectedDatasetId) {
    if (!datasetId) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const nextDocuments = await listKnowledgeDocuments(datasetId);
      setDocuments(nextDocuments);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function createDataset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const dataset = await createKnowledgeDataset({
        name: datasetName,
        description: datasetDescription || null,
        visibility: "tenant"
      });
      setDatasetName("");
      setDatasetDescription("");
      setNotice(`Dataset created: ${dataset.name}`);
      await refreshDatasets();
      setSelectedDatasetId(dataset.id);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function deleteDataset(datasetId: string) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await deleteKnowledgeDataset(datasetId);
      setNotice("Dataset deleted");
      setSelectedDatasetId("");
      await refreshDatasets();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function uploadDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedDatasetId || !uploadFile) {
      setError("Dataset and file are required");
      return;
    }

    const form = new FormData();
    form.append("dataset_id", selectedDatasetId);
    if (uploadTitle) {
      form.append("title", uploadTitle);
    }
    form.append("file", uploadFile);

    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const upload: UploadResponse = await uploadKnowledgeDocument(form);
      setUploadTitle("");
      setUploadFile(null);
      setNotice(`Upload queued: ${upload.parse_job.id}`);
      await refreshDocuments(selectedDatasetId);
      await refreshDatasets();
      await refreshVectorCollections();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function deleteDocument(documentId: string) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await deleteKnowledgeDocument(documentId);
      setNotice("Document deleted");
      await refreshDocuments();
      await refreshDatasets();
      await refreshVectorCollections();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function runRetrievalTest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const result = await runKnowledgeRetrievalTest({
        query: retrievalQuery,
        dataset_ids: selectedDatasetId ? [selectedDatasetId] : [],
        top_k: retrievalTopK,
        rerank: retrievalRerank
      });
      setRetrievalResult(result);
      setNotice(`Retrieval returned ${result.hits.length} hits`);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="AI Core" title="Knowledge">
      <section className="panel module-hero">
        <div>
          <div className="section-label">pivot-rag</div>
          <h2>Datasets and parse queue</h2>
        </div>
        <button
          className="secondary-action"
          disabled={busy}
          onClick={() => {
            void refreshDatasets();
            void refreshVectorCollections();
          }}
        >
          <RefreshCw size={16} aria-hidden="true" />
          <span>Refresh</span>
        </button>
      </section>

      <section className="metric-grid" aria-label="Knowledge metrics">
        <div className="metric-card neutral">
          <span>Datasets</span>
          <strong>{datasets.length}</strong>
        </div>
        <div className="metric-card good">
          <span>Documents</span>
          <strong>{documents.length}</strong>
        </div>
        <div className="metric-card warn">
          <span>Queued</span>
          <strong>{documents.filter((document) => document.parse_status === "queued").length}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Collections</span>
          <strong>{vectorCollections.length}</strong>
        </div>
      </section>

      {(notice || error) && (
        <section className={error ? "notice error" : "notice"}>
          <span>{error ?? notice}</span>
        </section>
      )}

      <section className="panel table-panel wide">
        <div className="table-header">
          <h2>Datasets</h2>
          <span>{datasets.length}</span>
        </div>
        <div className="data-table knowledge-table">
          <div className="data-row header">
            <span>Name</span>
            <span>Status</span>
            <span>Docs</span>
            <span>Visibility</span>
            <span>Actions</span>
          </div>
          {datasets.map((dataset) => (
            <div
              className={dataset.id === selectedDatasetId ? "data-row interactive active" : "data-row interactive"}
              key={dataset.id}
            >
              <span>
                <button className="link-button" onClick={() => setSelectedDatasetId(dataset.id)} type="button">
                  {dataset.name}
                </button>
              </span>
              <span>{dataset.status}</span>
              <span>{dataset.document_count}</span>
              <span>{dataset.visibility}</span>
              <span className="inline-actions">
                <button
                  aria-label={`Delete ${dataset.name}`}
                  className="icon-text-button danger"
                  disabled={busy}
                  onClick={() => deleteDataset(dataset.id)}
                  type="button"
                >
                  <Trash2 size={16} aria-hidden="true" />
                </button>
              </span>
            </div>
          ))}
          {datasets.length === 0 && <div className="empty-state">No datasets</div>}
        </div>
      </section>

      <section className="split-grid">
        <form className="panel knowledge-form" onSubmit={createDataset}>
          <div className="form-heading">
            <Database size={18} aria-hidden="true" />
            <h2>Dataset</h2>
          </div>
          <label className="field">
            <span>Name</span>
            <input
              onChange={(event) => setDatasetName(event.target.value)}
              required
              value={datasetName}
            />
          </label>
          <label className="field">
            <span>Description</span>
            <input
              onChange={(event) => setDatasetDescription(event.target.value)}
              value={datasetDescription}
            />
          </label>
          <button className="primary-action button-action" disabled={busy} type="submit">
            <Plus size={16} aria-hidden="true" />
            <span>Create</span>
          </button>
        </form>

        <form className="panel knowledge-form" onSubmit={uploadDocument}>
          <div className="form-heading">
            <Upload size={18} aria-hidden="true" />
            <h2>Upload</h2>
          </div>
          <label className="field">
            <span>Dataset</span>
            <input disabled value={selectedDataset?.name ?? ""} />
          </label>
          <label className="field">
            <span>Title</span>
            <input onChange={(event) => setUploadTitle(event.target.value)} value={uploadTitle} />
          </label>
          <label className="field">
            <span>File</span>
            <input
              className="file-input"
              onChange={(event) => setUploadFile(event.target.files?.[0] ?? null)}
              type="file"
            />
          </label>
          <button className="primary-action button-action" disabled={busy || !selectedDatasetId} type="submit">
            <Upload size={16} aria-hidden="true" />
            <span>Upload</span>
          </button>
        </form>
      </section>

      <section className="panel table-panel wide">
        <div className="table-header">
          <h2>Documents</h2>
          <span>{documents.length}</span>
        </div>
        <div className="data-table document-table">
          <div className="data-row header">
            <span>Title</span>
            <span>Document</span>
            <span>Parse</span>
            <span>Assets</span>
            <span>Actions</span>
          </div>
          {documents.map((document) => (
            <div className="data-row" key={document.id}>
              <span>
                <FileText size={15} aria-hidden="true" />
                {document.title}
              </span>
              <span className={`status-chip ${document.status}`}>{document.status}</span>
              <span className={`status-chip ${document.parse_status ?? "none"}`}>
                {document.parse_status ?? "none"}
              </span>
              <span>{document.asset_count}</span>
              <span className="inline-actions">
                <button
                  className="icon-text-button"
                  disabled={busy}
                  onClick={() => deleteDocument(document.id)}
                  type="button"
                >
                  <Trash2 size={16} aria-hidden="true" />
                </button>
              </span>
            </div>
          ))}
          {documents.length === 0 && <div className="empty-state">No documents</div>}
        </div>
      </section>

      <section className="panel table-panel wide">
        <div className="table-header">
          <h2>Vector Collections</h2>
          <span>{vectorCollections.length}</span>
        </div>
        <div className="data-table vector-table">
          <div className="data-row header">
            <span>Collection</span>
            <span>Model</span>
            <span>Shape</span>
            <span>Vectors</span>
            <span>Milvus</span>
          </div>
          {vectorCollections.map((collection) => (
            <div className="data-row" key={collection.id}>
              <span>
                <Layers3 size={15} aria-hidden="true" />
                {collection.collection_name}
              </span>
              <span>{collection.model_name ?? "unbound"}</span>
              <span>
                {collection.dimension} / {collection.metric_type} / {collection.index_type}
              </span>
              <span>{collection.embedding_count}</span>
              <span
                className={`status-chip ${collection.milvus_status}`}
                title={collection.milvus_message ?? undefined}
              >
                {collection.milvus_status}
              </span>
            </div>
          ))}
          {vectorCollections.length === 0 && <div className="empty-state">No vector collections</div>}
        </div>
      </section>

      <section className="panel retrieval-panel wide">
        <div className="table-header">
          <h2>Retrieval Test</h2>
          <span>{retrievalResult?.hits.length ?? 0}</span>
        </div>
        <form className="retrieval-form" onSubmit={runRetrievalTest}>
          <label className="field">
            <span>Query</span>
            <input
              onChange={(event) => setRetrievalQuery(event.target.value)}
              required
              value={retrievalQuery}
            />
          </label>
          <label className="field compact-field">
            <span>Top K</span>
            <input
              max={20}
              min={1}
              onChange={(event) => setRetrievalTopK(Number(event.target.value))}
              type="number"
              value={retrievalTopK}
            />
          </label>
          <label className="check-field">
            <input
              checked={retrievalRerank}
              onChange={(event) => setRetrievalRerank(event.target.checked)}
              type="checkbox"
            />
            <span>Rerank</span>
          </label>
          <button className="primary-action retrieval-submit" disabled={busy} type="submit">
            <Search size={16} aria-hidden="true" />
            <span>Run</span>
          </button>
        </form>
        {retrievalResult && (
          <div className="retrieval-summary">
            <span className={`status-chip ${retrievalResult.vector_status}`}>
              vector {retrievalResult.vector_status}
            </span>
            <span>vector hits {retrievalResult.vector_hit_count}</span>
            <span>keyword hits {retrievalResult.keyword_hit_count}</span>
            <span>recorded {retrievalResult.recorded_hit_count}</span>
          </div>
        )}
        <div className="data-table retrieval-table">
          <div className="data-row header">
            <span>Rank</span>
            <span>Document</span>
            <span>Scores</span>
            <span>Chunk</span>
          </div>
          {retrievalResult?.hits.map((hit) => (
            <div className="data-row" key={hit.chunk_id}>
              <span>{hit.rank}</span>
              <span>
                <strong>{hit.document_title}</strong>
                <small>{hit.section_path ?? (hit.page_no ? `page ${hit.page_no}` : "chunk")}</small>
              </span>
              <span>
                <small>hybrid {formatScore(hit.hybrid_score)}</small>
                <small>rerank {formatScore(hit.rerank_score)}</small>
                <small>{hit.sources.join("+")}</small>
              </span>
              <span>{hit.content}</span>
            </div>
          ))}
          {retrievalResult && retrievalResult.hits.length === 0 && (
            <div className="empty-state">No retrieval hits</div>
          )}
        </div>
      </section>
    </AdminShell>
  );
}

function formatScore(value: number | null) {
  return typeof value === "number" ? value.toFixed(3) : "none";
}
