export type KnowledgeDataset = {
  id: string;
  name: string;
  description: string | null;
  status: string;
  visibility: string;
  document_count: number;
  created_at: string;
  updated_at: string;
};

export type KnowledgeDocument = {
  id: string;
  dataset_id: string;
  title: string;
  source_uri: string | null;
  status: string;
  asset_count: number;
  parse_job_id: string | null;
  parse_status: string | null;
  created_at: string;
  updated_at: string;
};

export type KnowledgeUploadResponse = {
  document: {
    id: string;
    title: string;
    status: string;
  };
  asset: {
    id: string;
    asset_type: string;
    mime_type: string | null;
  };
  parse_job: {
    id: string;
    status: string;
  };
  scheduler_job_id: string;
};

export type VectorCollection = {
  id: string;
  collection_name: string;
  model_profile_id: string | null;
  model_name: string | null;
  dimension: number;
  metric_type: string;
  index_type: string;
  status: string;
  embedding_count: number;
  last_embedding_at: string | null;
  milvus_configured: boolean;
  milvus_status: string;
  milvus_message: string | null;
};

export type RetrievalHit = {
  rank: number;
  chunk_id: string;
  dataset_id: string;
  document_id: string;
  document_title: string;
  content: string;
  page_no: number | null;
  section_path: string | null;
  sources: string[];
  vector_score: number | null;
  keyword_score: number | null;
  hybrid_score: number;
  rerank_score: number | null;
};

export type RetrievalResponse = {
  query: string;
  top_k: number;
  rerank_enabled: boolean;
  vector_status: string;
  vector_error: string | null;
  vector_hit_count: number;
  keyword_hit_count: number;
  recorded_hit_count: number;
  hits: RetrievalHit[];
};

export type CreateKnowledgeDatasetRequest = {
  name: string;
  description: string | null;
  visibility: string;
};

export type RetrievalTestRequest = {
  query: string;
  dataset_ids: string[];
  top_k: number;
  rerank: boolean;
};
