UPDATE ai_model_deployment
SET
    endpoint_zone = COALESCE(endpoint_zone, network_zone, 'public'),
    egress_allowed = true,
    metadata = COALESCE(metadata, '{}'::jsonb) || jsonb_build_object(
        'egress_approval',
        'migration_0034_demo_model_egress_approval',
        'approval_scope',
        'local_demo_model_routes',
        'approved_at',
        now()
    ),
    updated_at = now()
WHERE id = '00000000-0000-0000-0000-000000002002'::uuid;
