#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

BACKEND_HOST="${PIVOT_POC_HOST:-127.0.0.1}"
BACKEND_PORT="${PIVOT_POC_BACKEND_PORT:-62601}"
RUST_ROLLBACK_PORT="${PIVOT_POC_RUST_ROLLBACK_PORT:-62611}"
ADMIN_PORT="${PIVOT_POC_ADMIN_PORT:-62602}"
TRAINING_PORT="${PIVOT_POC_TRAINING_PORT:-62603}"
CHAT_PORT="${PIVOT_POC_CHAT_PORT:-62604}"
AGENT_WORKSPACE_PORT="${PIVOT_POC_AGENT_WORKSPACE_PORT:-62605}"
PARSER_PORT="${PIVOT_POC_PARSER_PORT:-62606}"
CUSTOMER_SERVICE_PORT="${PIVOT_POC_CUSTOMER_SERVICE_PORT:-62607}"

BACKEND_URL="http://${BACKEND_HOST}:${BACKEND_PORT}"
DATABASE_URL_DEFAULT="postgres://pivot:pivot@localhost:55432/pivot"
DATABASE_URL_VALUE="${DATABASE_URL:-$DATABASE_URL_DEFAULT}"

usage() {
  cat <<'USAGE'
Usage: scripts/run-poc.sh <env|commands|ports>

Commands:
  env       Check local tools, env files, and POC port availability.
  commands  Print local POC startup commands without starting services.
  ports     Print the local POC port map.
USAGE
}

status_line() {
  local state="$1"
  local label="$2"
  local detail="$3"
  printf '%-7s %-34s %s\n' "$state" "$label" "$detail"
}

has_command() {
  command -v "$1" >/dev/null 2>&1
}

check_command() {
  local binary="$1"
  local label="$2"
  if has_command "$binary"; then
    status_line "ok" "$label" "$(command -v "$binary")"
  else
    status_line "missing" "$label" "install ${binary}"
  fi
}

port_in_use() {
  local port="$1"
  if has_command lsof; then
    lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1
  elif has_command nc; then
    nc -z "$BACKEND_HOST" "$port" >/dev/null 2>&1
  else
    return 2
  fi
}

check_port() {
  local label="$1"
  local port="$2"
  if port_in_use "$port"; then
    status_line "busy" "$label" "${BACKEND_HOST}:${port}"
  else
    status_line "ok" "$label" "${BACKEND_HOST}:${port}"
  fi
}

print_ports() {
  cat <<PORTS
Pivot local POC ports:
  backend (python)        ${BACKEND_HOST}:${BACKEND_PORT}
  admin                   ${BACKEND_HOST}:${ADMIN_PORT}
  training-web            ${BACKEND_HOST}:${TRAINING_PORT}
  chat-web                ${BACKEND_HOST}:${CHAT_PORT}
  agent-workspace         ${BACKEND_HOST}:${AGENT_WORKSPACE_PORT}
  parser-worker           ${BACKEND_HOST}:${PARSER_PORT}
  customer-service-agent  ${BACKEND_HOST}:${CUSTOMER_SERVICE_PORT}
PORTS
}

check_env() {
  cd "$ROOT_DIR"

  echo "Pivot local POC environment"
  echo
  status_line "info" "root" "$ROOT_DIR"
  if [ -f ".env" ]; then
    status_line "ok" ".env" "present"
  else
    status_line "missing" ".env" "copy .env.example to .env"
  fi
  if [ -f ".env.example" ]; then
    status_line "ok" ".env.example" "present"
  else
    status_line "missing" ".env.example" "required"
  fi
  for env_file in admin/.env.example apps/chat-web/.env.example apps/training-web/.env.example apps/agent-workspace/.env.example apps/customer-service-agent/.env.example; do
    if [ -f "$env_file" ]; then
      status_line "ok" "$env_file" "present"
    else
      status_line "missing" "$env_file" "required"
    fi
  done
  status_line "info" "DATABASE_URL" "$DATABASE_URL_VALUE"
  status_line "info" "PIVOT_PYTHON_HTTP_ADDR" "${BACKEND_HOST}:${BACKEND_PORT}"
  status_line "info" "NEXT_PUBLIC_API_BASE_URL" "$BACKEND_URL"
  echo
  echo "Tools:"
  check_command npm "Node npm"
  check_command python3 "Python"
  check_command uv "uv"
  check_command docker "Docker"
  if docker compose version >/dev/null 2>&1; then
    status_line "ok" "Docker Compose" "docker compose"
  else
    status_line "missing" "Docker Compose" "install Docker Compose plugin"
  fi
  status_line "ok" "migration runner" "make db-create && make db-migrate"
  echo
  echo "Ports:"
  check_port "backend (python)" "$BACKEND_PORT"
  check_port "admin" "$ADMIN_PORT"
  check_port "training-web" "$TRAINING_PORT"
  check_port "chat-web" "$CHAT_PORT"
  check_port "agent-workspace" "$AGENT_WORKSPACE_PORT"
  check_port "parser-worker" "$PARSER_PORT"
  check_port "customer-service-agent" "$CUSTOMER_SERVICE_PORT"
}

print_commands() {
  cd "$ROOT_DIR"

  cat <<COMMANDS
Pivot local POC commands

These commands are printed only; this script does not start services.

1. Prepare env:
   cp .env.example .env
   export DATABASE_URL=${DATABASE_URL_VALUE}
   export PIVOT_PYTHON_HTTP_ADDR=${BACKEND_HOST}:${BACKEND_PORT}
   export NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL}
   export PIVOT_BACKEND_URL=${BACKEND_URL}

2. Start infrastructure:
   make infra-up

3. Create and migrate database:
   make db-create
   make db-migrate

4. Start Python backend:
   PIVOT_PYTHON_HTTP_ADDR=${BACKEND_HOST}:${BACKEND_PORT} DATABASE_URL=${DATABASE_URL_VALUE} uv run --project python-backend pivot-api

   Point frontends and smoke checks at Python backend:
   export NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL}
   export PIVOT_BACKEND_URL=${BACKEND_URL}

5. Start Admin:
   cd admin && NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL} npx next dev --hostname ${BACKEND_HOST} --port ${ADMIN_PORT}

6. Start Training Web:
   cd apps/training-web && NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL} npx next dev --hostname ${BACKEND_HOST} --port ${TRAINING_PORT}

7. Start Chat Web:
   cd apps/chat-web && NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL} npx next dev --hostname ${BACKEND_HOST} --port ${CHAT_PORT}

8. Start Agent Workspace:
   cd apps/agent-workspace && NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL} npx next dev --hostname ${BACKEND_HOST} --port ${AGENT_WORKSPACE_PORT}

9. Start Customer-Service Agent:
   cd apps/customer-service-agent && NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL} npx next dev --hostname ${BACKEND_HOST} --port ${CUSTOMER_SERVICE_PORT}

10. Start parser worker:
   PIVOT_BACKEND_URL=${BACKEND_URL} PIVOT_PARSER_PORT=${PARSER_PORT} PYTHONPATH=services/parser-worker/src python3 -m pivot_parser_worker.main

11. Agent worker runtime:
   cd python-backend && PIVOT_AGENT_WORKER_ENABLED=true PIVOT_QUEUE_BACKEND=postgres DATABASE_URL=${DATABASE_URL_VALUE} uv run pivot-worker agent --loop
   The local worker uses the Postgres ai_agent_run_queue and supports mock success/failure payloads for smoke checks.

12. Eval worker runtime:
   cd python-backend && PIVOT_EVAL_WORKER_ENABLED=true PIVOT_QUEUE_BACKEND=postgres DATABASE_URL=${DATABASE_URL_VALUE} uv run pivot-worker eval --loop

13. Optional RabbitMQ:
   docker compose -f infra/docker-compose.poc.yml --profile rabbitmq up -d rabbitmq
   PIVOT_QUEUE_BACKEND=rabbitmq PIVOT_RABBITMQ_URL=amqp://pivot:pivot@localhost:5672/%2f PIVOT_PYTHON_HTTP_ADDR=${BACKEND_HOST}:${BACKEND_PORT} DATABASE_URL=${DATABASE_URL_VALUE} uv run --project python-backend pivot-api

14. Verification:
   scripts/run-poc.sh env
   make production-readiness
   make perf-smoke
COMMANDS
}

case "${1:-}" in
  env)
    check_env
    ;;
  commands)
    print_commands
    ;;
  ports)
    print_ports
    ;;
  -h|--help|help|"")
    usage
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
