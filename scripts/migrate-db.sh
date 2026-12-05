#!/usr/bin/env bash
# Apply pending SQL migrations without recreating or deleting database volumes.
set -euo pipefail

cd "$(dirname "$0")/.."

docker compose exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d orkestra -v ON_ERROR_STOP=1 -c "
    CREATE TABLE IF NOT EXISTS schema_migrations (
      version text PRIMARY KEY,
      applied_at timestamptz NOT NULL DEFAULT now()
    );
  "'

for migration in db/migrations/*.sql; do
  [ -f "$migration" ] || continue
  version=$(basename "$migration" .sql)

  applied=$(docker compose exec -T postgres sh -c \
    'psql -U "$POSTGRES_USER" -d orkestra -v ON_ERROR_STOP=1 -v version="$1" -tA' \
    sh "$version" <<'SQL'
SELECT 1 FROM schema_migrations WHERE version = :'version';
SQL
  )

  if [ "$applied" = "1" ]; then
    echo "skip: $version already applied"
    continue
  fi

  echo "apply: $version"
  docker compose exec -T postgres sh -c \
    'psql -U "$POSTGRES_USER" -d orkestra -v ON_ERROR_STOP=1' < "$migration"
  echo "ok: $version"
done
