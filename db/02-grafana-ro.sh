#!/bin/sh
# Create the read-only Grafana role during first-time PostgreSQL initialization.
set -eu

psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d orkestra <<'SQL'
\getenv pw GRAFANA_DB_PASSWORD
CREATE ROLE grafana_ro LOGIN PASSWORD :'pw';
GRANT CONNECT ON DATABASE orkestra TO grafana_ro;
GRANT USAGE ON SCHEMA public TO grafana_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO grafana_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO grafana_ro;
SQL
