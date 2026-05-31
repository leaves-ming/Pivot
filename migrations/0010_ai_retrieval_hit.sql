CREATE TABLE IF NOT EXISTS ai_retrieval_hit (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    query TEXT NOT NULL,
    query_hash TEXT NOT NULL,
    chunk_id UUID REFERENCES ai_chunk(id) ON DELETE SET NULL,
    dataset_id UUID REFERENCES ai_dataset(id) ON DELETE SET NULL,
    document_id UUID REFERENCES ai_document(id) ON DELETE SET NULL,
    rank INTEGER NOT NULL,
    source TEXT NOT NULL,
    vector_score REAL,
    keyword_score REAL,
    hybrid_score REAL,
    rerank_score REAL,
    model_profile_id UUID REFERENCES ai_model_profile(id),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_retrieval_hit_tenant_created
    ON ai_retrieval_hit (tenant_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_retrieval_hit_chunk
    ON ai_retrieval_hit (chunk_id);
