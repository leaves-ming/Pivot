ALTER TABLE ai_media_job
    ADD COLUMN IF NOT EXISTS error_message TEXT,
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE INDEX IF NOT EXISTS idx_ai_media_job_tenant_created
    ON ai_media_job (tenant_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_media_asset_tenant_created
    ON ai_media_asset (tenant_id, created_at DESC);

INSERT INTO ai_model_profile (
    id,
    deployment_id,
    model_name,
    model_kind,
    capabilities,
    limits,
    embedding_spec,
    rerank_spec,
    cost_spec,
    enabled
)
VALUES (
    '00000000-0000-0000-0000-000000002006',
    '00000000-0000-0000-0000-000000002002',
    'demo-image-model',
    'vlm',
    '{"image_generation": true, "image_edit": false}'::jsonb,
    '{"max_width": 2048, "max_height": 2048}'::jsonb,
    '{}'::jsonb,
    '{}'::jsonb,
    '{"unit": "image", "per_image": 0}'::jsonb,
    true
)
ON CONFLICT DO NOTHING;

INSERT INTO ai_model_route (id, tenant_id, app_id, task, model_kind, model_profile_id, priority, enabled)
VALUES (
    '00000000-0000-0000-0000-000000003004',
    '00000000-0000-0000-0000-000000000101',
    '00000000-0000-0000-0000-000000004001',
    'media.image.generate',
    'vlm',
    '00000000-0000-0000-0000-000000002006',
    100,
    true
)
ON CONFLICT DO NOTHING;

INSERT INTO ai_tool (
    id,
    tenant_id,
    code,
    name,
    description,
    tool_type,
    input_schema,
    output_schema,
    permission_code,
    risk_level,
    approval_policy,
    timeout_seconds,
    metadata,
    enabled
)
VALUES (
    '00000000-0000-0000-0000-000000016002',
    '00000000-0000-0000-0000-000000000101',
    'media_generate_image',
    'Media Image Generator',
    'Creates an auditable media generation job and stores the generated preview asset.',
    'media',
    '{
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string"},
            "size": {"type": "string"},
            "style": {"type": "string"},
            "negative_prompt": {"type": "string"}
        }
    }'::jsonb,
    '{
        "type": "object",
        "required": ["job_id", "asset_id", "preview_url", "status"],
        "properties": {
            "job_id": {"type": "string"},
            "asset_id": {"type": "string"},
            "preview_url": {"type": "string"},
            "status": {"type": "string"},
            "mime_type": {"type": "string"},
            "model": {"type": "object"}
        }
    }'::jsonb,
    'ai:tool:media_generate',
    'medium',
    '{"mode": "auto"}'::jsonb,
    60,
    '{"executor": "media_generation", "provider": "mock", "model_task": "media.image.generate"}'::jsonb,
    true
)
ON CONFLICT (tenant_id, code)
DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    tool_type = EXCLUDED.tool_type,
    input_schema = EXCLUDED.input_schema,
    output_schema = EXCLUDED.output_schema,
    permission_code = EXCLUDED.permission_code,
    risk_level = EXCLUDED.risk_level,
    approval_policy = EXCLUDED.approval_policy,
    timeout_seconds = EXCLUDED.timeout_seconds,
    metadata = EXCLUDED.metadata,
    enabled = EXCLUDED.enabled,
    updated_at = now();

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:media_generate')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'customer_admin'
  AND NOT ('ai:tool:media_generate' = ANY(permission_codes));
