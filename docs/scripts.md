# Orkestra maintenance

Run commands from the repository root. Required local tools: Bash, Python 3.11+, jq, Docker Compose v2.

## Safe Git workflow

Inspect changes before staging. Never stage the entire working tree blindly.

```bash
git status --short
git add -p
git diff --cached --check
git diff --cached --stat
bash scripts/check-secrets.sh
git commit -m "fix(scope): describe the change"
```

The pre-commit hook can be enabled once per clone:

```bash
git config core.hooksPath .githooks
```

The security scanner reports only the file, line, and finding category. It never prints the matched secret or personal identifier. CI also scans reachable Git history with full checkout history.

## Stack status and lifecycle

```bash
docker compose ps
docker compose logs --tail 50 <service>
docker compose up -d
docker compose down
```

Never use `docker compose down -v` for routine maintenance. The `-v` option removes named volumes and destroys persistent data.

## Database migrations

PostgreSQL init scripts run only when the data volume is first created. For existing installations, apply versioned migrations explicitly:

```bash
bash scripts/migrate-db.sh
```

Migrations are transactional and tracked in `schema_migrations`. The runner does not recreate or delete volumes. Review each SQL migration before applying it to a production database.

## Database inspection

Use read-only queries and avoid copying raw user input into tickets or public chats.

```bash
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d orkestra -c "SELECT id, pipeline_name, status, created_at FROM pipeline_runs ORDER BY id DESC LIMIT 5;"'
```

## GPU and model

```bash
docker compose exec ollama ollama ps
bash scripts/check-gpu.sh
```

The GPU check reports placement only. It does not unload models or restart services.

## Backups and restore verification

```bash
bash scripts/backup-db.sh
bash scripts/restore-check.sh
```

Backups for both `orkestra` and `n8n` are written under `backups/` with restrictive permissions. Old backups are never pruned by default. To explicitly keep only the newest seven per database, use `PRUNE_BACKUPS=1 KEEP=7 bash scripts/backup-db.sh`; this deletes older backup archives. Keep the directory out of Git and store copies in an encrypted, access-controlled location.

Restore verification creates uniquely named temporary databases, compares the Orkestra tables and n8n workflow/credential/execution tables, then removes only those temporary databases. Run it while no pipeline or n8n executions are active. It does not restore over production databases.

## Workflow export

After editing workflows in n8n:

```bash
bash scripts/export-workflows.sh
bash scripts/check-prompts.sh
```

Exports are structurally validated and scanned before publication. Existing exports are not pruned by default. Only use `PRUNE_STALE=1` after confirming that n8n is the source of truth and that every stale export is intentionally obsolete.

## PII-safe diagnostics

`snapshot.sh` masks common emails, international phone numbers, IPv4 addresses, JWTs, bearer tokens, API keys, and private-key blocks before printing diagnostic output. Pipeline input is limited to 4000 characters. Pipeline and global error-workflow payloads are also sanitized before application-database persistence. n8n execution payload persistence is disabled for successful, failed, progress, and manual executions; execution metadata and error summaries may still contain operational text. The 336-hour setting is a secondary pruning limit, not a payload-retention promise.

For ad-hoc text:

```bash
printf '%s\n' "$TEXT" | python3 -m src.pii_mask
```

Masking is best-effort, not a guarantee of anonymization. Review diagnostic output before sharing it; names, free-form addresses, and unusual identifiers may require manual redaction.

## Tests and local validation

```bash
python3 -m py_compile src/*.py
python3 -m unittest discover -s tests -p 'test_*.py' -v
for file in scripts/*.sh .githooks/pre-commit db/*.sh; do bash -n "$file"; done
bash scripts/check-prompts.sh
python3 -m src.pii_mask --check-files workflows/*.json .env.example
created_env=0
if [ ! -f .env ]; then
  cp .env.example .env
  created_env=1
fi
if [ "$created_env" -eq 1 ]; then
  trap 'rm -f .env' EXIT
fi
docker compose config --quiet
```

CI runs the repository checks on pushes and pull requests. A clean Compose configuration check validates syntax only; it does not start containers or prove runtime health.
