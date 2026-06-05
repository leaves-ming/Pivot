UPDATE ai_dataset
SET visibility = 'private',
    updated_at = now()
WHERE id = '00000000-0000-0000-0000-000000006101'
  AND tenant_id = '00000000-0000-0000-0000-000000000101'
  AND visibility <> 'private';

