PYTHON_BACKEND_URL ?= http://127.0.0.1:62601
PYTHON_BACKEND_SMOKE_TARGETS ?= production-readiness agent-runtime-smoke perf-smoke

.PHONY: help python-fmt python-check python-test python-backend-fmt python-backend-typecheck python-backend-test python-backend-contract python-backend-api python-backend-smoke-matrix api-contract-inventory json-check template-smoke frontend-lint frontend-typecheck frontend-test migration-check eval-ci-guard rag-smoke-eval rag-acl-smoke eval-system-smoke agent-runtime-smoke delivery-smoke production-readiness backup-restore-drill perf-smoke scale-metrics poc-env poc-commands ci-gate db-create db-migrate infra-up infra-down status

help:
	@echo "Pivot development commands"
	@echo "  make python-fmt    Check parser-worker Python formatting"
	@echo "  make python-check  Compile parser-worker Python files"
	@echo "  make python-test   Run parser-worker Python tests"
	@echo "  make python-backend-fmt Run Python backend ruff format and lint checks"
	@echo "  make python-backend-typecheck Run Python backend mypy checks"
	@echo "  make python-backend-test Run Python backend pytest suite"
	@echo "  make python-backend-contract Run Python backend contract tests"
	@echo "  make python-backend-api Start Python backend with uv"
	@echo "  make python-backend-smoke-matrix Run Python backend smoke matrix"
	@echo "  make api-contract-inventory Print Python and frontend API route inventory"
	@echo "  make json-check    Validate package and tsconfig JSON files"
	@echo "  make template-smoke Validate delivery template packages on disk"
	@echo "  make frontend-lint Run TypeScript lint for all apps"
	@echo "  make frontend-typecheck Run TypeScript typecheck for all apps"
	@echo "  make frontend-test Run TypeScript tests for all apps when present"
	@echo "  make migration-check Validate SQL migration filenames"
	@echo "  make eval-ci-guard Detect prompt/parser/chunk/model route changes"
	@echo "  make rag-smoke-eval Run 10-case RAG ask/citation smoke eval"
	@echo "  make rag-acl-smoke Run RAG tenant/resource ACL smoke checks"
	@echo "  make eval-system-smoke Run M5 eval dataset through backend"
	@echo "  make agent-runtime-smoke Run P3 Agent runtime API smoke checks"
	@echo "  make delivery-smoke Run M6 delivery template smoke check"
	@echo "  make production-readiness Run M7 readiness checks"
	@echo "  make backup-restore-drill Create local restore drill manifest"
	@echo "  make perf-smoke    Run lightweight health latency smoke"
	@echo "  make scale-metrics Report local scale and complexity metrics"
	@echo "  make poc-env       Check local POC env and port availability"
	@echo "  make poc-commands  Print local POC startup commands"
	@echo "  make ci-gate       Run local CI gates that do not require a live backend"
	@echo "  make db-create     Create PostgreSQL database using Python backend deps"
	@echo "  make db-migrate    Run root SQL migrations using Python backend deps"
	@echo "  make infra-up      Start POC infrastructure"
	@echo "  make infra-down    Stop POC infrastructure"
	@echo "  make status        Show git status"

python-fmt:
	python3 -m ruff format --check services/parser-worker/src services/parser-worker/tests

python-check:
	python3 -m py_compile services/parser-worker/src/pivot_parser_worker/*.py
	PYTHONPATH=services/parser-worker/src python3 -m unittest discover services/parser-worker/tests

python-test:
	PYTHONPATH=services/parser-worker/src python3 -m unittest discover services/parser-worker/tests

python-backend-fmt:
	cd python-backend && uv run --extra dev ruff format --check src tests
	cd python-backend && uv run --extra dev ruff check src tests

python-backend-typecheck:
	cd python-backend && uv run --extra dev mypy src

python-backend-test:
	cd python-backend && uv run --extra dev pytest

python-backend-contract:
	cd python-backend && uv run --extra dev pytest tests/contracts

python-backend-api:
	cd python-backend && uv run pivot-api

python-backend-smoke-matrix:
	@for target in $(PYTHON_BACKEND_SMOKE_TARGETS); do \
		echo "==> $$target PIVOT_BACKEND_URL=$(PYTHON_BACKEND_URL)"; \
		PIVOT_BACKEND_URL="$(PYTHON_BACKEND_URL)" $(MAKE) --no-print-directory $$target || exit $$?; \
	done

api-contract-inventory:
	python3 scripts/api_contract_inventory.py

json-check:
	node -e "const fs=require('fs'); for (const f of ['package.json','admin/package.json','admin/tsconfig.json','apps/chat-web/package.json','apps/chat-web/tsconfig.json','apps/training-web/package.json','apps/training-web/tsconfig.json','apps/agent-workspace/package.json','apps/agent-workspace/tsconfig.json','apps/customer-service-agent/package.json','apps/customer-service-agent/tsconfig.json']) { JSON.parse(fs.readFileSync(f,'utf8')); console.log('ok', f); }"

template-smoke:
	python3 scripts/template_package_smoke.py templates/llm-chat
	python3 scripts/template_package_smoke.py templates/knowledge-base-chat
	python3 scripts/template_package_smoke.py templates/agent-workspace
	python3 scripts/template_package_smoke.py templates/training-app
	python3 scripts/template_package_smoke.py templates/customer-service-agent

frontend-lint:
	npm run lint

frontend-typecheck:
	npm run typecheck

frontend-test:
	npm test --workspaces --if-present

migration-check:
	node -e "const fs=require('fs'); const bad=fs.readdirSync('migrations').filter(f=>f.endsWith('.sql')&&!/^[0-9]{4}_[a-z0-9_]+\\.sql$$/.test(f)); if (bad.length) { console.error('bad migration filenames:', bad.join(', ')); process.exit(1); } console.log('migration filenames ok');"

eval-ci-guard:
	python3 scripts/eval_ci_guard.py

rag-smoke-eval:
	python3 scripts/rag_smoke_eval.py

rag-acl-smoke:
	python3 scripts/rag_acl_smoke.py

eval-system-smoke:
	python3 scripts/eval_system_smoke.py

agent-runtime-smoke:
	python3 scripts/agent_runtime_smoke.py

delivery-smoke:
	python3 scripts/delivery_smoke.py

production-readiness:
	python3 scripts/production_readiness.py

backup-restore-drill:
	python3 scripts/backup_restore_drill.py

perf-smoke:
	python3 scripts/perf_smoke.py

scale-metrics:
	python3 scripts/scale_metrics.py

poc-env:
	scripts/run-poc.sh env

poc-commands:
	scripts/run-poc.sh commands

ci-gate: python-backend-fmt python-backend-typecheck python-backend-test json-check migration-check eval-ci-guard frontend-typecheck frontend-test

db-create:
	uv run --project python-backend python scripts/db_migrate.py create

db-migrate:
	uv run --project python-backend python scripts/db_migrate.py migrate

infra-up:
	docker compose -f infra/docker-compose.poc.yml up -d

infra-down:
	docker compose -f infra/docker-compose.poc.yml down

status:
	git status --short --branch
