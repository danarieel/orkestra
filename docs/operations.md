# Operations

This document covers routine maintenance for a local Orkestra deployment. It does not replace the security guidance in [security.md](security.md).

## Start and inspect the stack

```bash
docker compose up -d
docker compose ps
docker compose logs --tail 100
```

The stack exposes n8n on `127.0.0.1:5678`, Ollama on `127.0.0.1:11434`, PostgreSQL on `127.0.0.1:5432`, and Grafana on `127.0.0.1:3000`.

To print a sanitized status snapshot:

```bash
./scripts/snapshot.sh
```

Review the output before sharing it. Masking is best-effort.

## Update the repository and n8n workflows

Pulling Git changes updates files on disk. It does not update workflows already stored in n8n.

1. Review the repository changes and `.env.example` for newly required settings. Do not overwrite the existing `.env`.
2. Apply any documented database migrations with the migration procedure in the repository contribution guide. Do not remove or recreate named volumes as an update shortcut.
3. Import the changed workflow exports into n8n. Import `error-handler.json` before `pipeline-v0.json`.
4. Re-select PostgreSQL credentials in nodes if the import created unresolved credential references.
5. Verify **Settings → Error workflow** on `pipeline-v0`.
6. Publish the workflow and submit a smoke-test input.
7. Check the resulting `pipeline_runs` and `agent_tasks` records and the Grafana dashboard.

Prompt Code nodes are maintained in `prompts/*.js`. Keep them synchronized with the corresponding nodes in the workflow exports:

```bash
bash scripts/check-prompts.sh
```

## Back up PostgreSQL

Create dumps of both application and n8n databases:

```bash
bash scripts/backup-db.sh
```

Backups are stored under `backups/` and are not pruned by default. To keep only the latest seven archives per database:

```bash
PRUNE_BACKUPS=1 KEEP=7 bash scripts/backup-db.sh
```

This explicitly deletes older backup archives. Confirm the retention setting before running it.

## Verify restore capability

Run the restore check when no pipeline executions are active:

```bash
bash scripts/restore-check.sh
```

The script restores both dumps into temporary databases, compares key Orkestra and n8n tables, and removes only the temporary databases it created. It does not restore over the live databases.

A successful backup is not proof that a restore will work. Run this check before releases and after changes to backup or database scripts.

## Common diagnostics

| Symptom | Command or location |
|---|---|
| Service is unhealthy | `docker compose ps` |
| Service startup failure | `docker compose logs --tail 100 <service>` |
| Model is unavailable | `docker compose exec ollama ollama list` |
| Model is using CPU unexpectedly | `docker compose exec ollama ollama ps` |
| Pipeline failed | `pipeline_runs.error`, `agent_tasks.error`, n8n Executions |
| Dashboard has no data | Grafana datasource, PostgreSQL connectivity, and `grafana_ro` role |

Do not paste raw execution exports, database dumps, or unreviewed logs into public issues.

## Stop services

```bash
docker compose stop
```

This stops containers without deleting named volumes. Do not use `docker compose down -v` as a routine cleanup or troubleshooting command: it deletes persistent data.


## Watchdog safety boundary

The watchdog runs on a schedule and only marks a run failed when it is still `running`, older than 35 minutes, and has no `n8n_execution_id`. It deliberately does not infer that a known n8n execution is dead from its age alone. The current workflow does not query n8n's separate execution database for live status, so long-running executions with an ID require inspection in the n8n Executions UI. This conservative behavior avoids false failures but cannot automatically recover every hung execution.
