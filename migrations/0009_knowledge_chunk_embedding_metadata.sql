ALTER TABLE ai_embedding
ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE INDEX IF NOT EXISTS idx_ai_chunk_tenant_dataset_document
    ON ai_chunk (tenant_id, dataset_id, document_id);

CREATE INDEX IF NOT EXISTS idx_ai_chunk_hash
    ON ai_chunk (tenant_id, dataset_id, hash);

CREATE INDEX IF NOT EXISTS idx_ai_embedding_collection
    ON ai_embedding (tenant_id, vector_collection_id);
