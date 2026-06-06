UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:knowledge:read')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'customer_admin'
  AND NOT ('ai:knowledge:read' = ANY(permission_codes));
