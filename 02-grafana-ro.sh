#!/bin/sh
# Создаёт роль grafana_ro (только чтение) при первой инициализации тома Postgres.
set -e
psql -v ON_ERROR_STOP=1 -v pw="$GRAFANA_DB_PASSWORD" -U "$POSTGRES_USER" -d orkestra <<'SQL'
CREATE ROLE grafana_ro LOGIN PASSWORD :'pw';
GRANT CONNECT ON DATABASE orkestra TO grafana_ro;
GRANT USAGE ON SCHEMA public TO grafana_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO grafana_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO grafana_ro;
SQL
