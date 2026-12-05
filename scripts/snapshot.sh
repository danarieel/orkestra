#!/usr/bin/env bash
# Снимок состояния Orkestra одним блоком: удобно вставлять в чат с ассистентом.
# Не печатает секреты. Показывает первые 50 символов последних мыслей из pipeline_runs.
set -euo pipefail

cd "$(dirname "$0")/.."

sql() {
  docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d orkestra -P pager=off' <<< "$1"
}

echo "=== $(date '+%F %T') ==="

echo "--- контейнеры ---"
docker compose ps --format 'table {{.Service}}\t{{.Status}}'

echo "--- модель в памяти ---"
docker compose exec -T ollama ollama ps

echo "--- последние запуски ---"
sql "SELECT r.id, r.pipeline_name, r.status, r.finished_at IS NOT NULL AS done, count(t.id) AS tasks, r.created_at::timestamp(0) AS created, left(r.input->>'thought', 50) AS thought FROM pipeline_runs r LEFT JOIN agent_tasks t ON t.run_id = r.id GROUP BY r.id ORDER BY r.id DESC LIMIT 5;" | python3 -m src.pii_mask

echo "--- последние попытки агентов ---"
sql "SELECT id, run_id, agent_id, stage, status, prompt_tokens AS p_tok, completion_tokens AS c_tok, duration_ms FROM agent_tasks ORDER BY id DESC LIMIT 5;"

echo "--- ошибки и предупреждения n8n (последние 5) ---"
docker compose logs --tail 200 n8n 2>&1 | grep -iE "error|warn" | grep -viE "DeprecationWarning|trace-deprecation" | python3 -m src.pii_mask | tail -5 || true

echo "--- git ---"
git status --short
git log --oneline -3