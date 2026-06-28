# Delivery Templates

M6 template manifests use `delivery.template.v1`.

Required top-level fields:

- `schema_version`: must be `delivery.template.v1`.
- `roles`: tenant roles and permission codes.
- `apps`: frontend app configs, entry URLs, visible roles, and default datasets.
- `smoke_checks`: checks the delivery smoke runner should execute.

Supported optional fields:

- `tenant`, `branding`, `menus`, `model_routes`, `datasets`, `prompts`, `skills`, `tools`, `connectors`, `plugins`, `triggers`, `eval_sets`, `frontend`, and `manual_steps`.

Directory packages are the editable source format:

```text
templates/<template-code>/
  template.json
  README.md
  smoke.py
```

The backend can import a package with `POST /api/admin/delivery/templates`:

```json
{
  "source_path": "training-app"
}
```

The existing `training-app.template.yml` is kept as a legacy reference. New and updated customer delivery packages should use `template.json`.

Local package checks:

```bash
python3 scripts/template_package_smoke.py templates/training-app
python3 templates/customer-service-agent/smoke.py
```

The backend also stores seeded templates in `ai_template.manifest` as JSONB so existing smoke scripts can run without a manual import step.
