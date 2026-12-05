# Orkestra

[English](README.md) | [Русский](docs/readme-ru.md)

Orkestra is a self-hosted pipeline that turns a raw thought into a reviewed plan using three local LLM agents. n8n orchestrates the workflow, Ollama runs the model, PostgreSQL stores run and agent-attempt history, and Grafana provides observability.

**Status:** v0.1.0 · Local single-machine deployment · MIT

![n8n workflow](docs/img/n8n-canvas.png)

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [Stack](#stack)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [n8n setup](#n8n-setup)
- [Operations](#operations)
- [Security and privacy](#security-and-privacy)
- [Limitations](#limitations)
- [Documentation](#documentation)
- [License](#license)

## Features

- **Dispatcher:** classifies input as `idea`, `improvement`, `bug`, `question`, or `other`.
- **Analyst:** answers questions, diagnoses bugs, or prepares a structured implementation plan.
- **Reviewer:** checks the Dispatcher classification and Analyst output; returns `approved`, `revise`, or `reject`.
- **Audit trail:** stores each run and agent attempt, including validated output, token counts, timings, and errors.
- **Failure handling:** validates model responses, records explicit failures, uses an n8n Error Workflow, and detects stale runs with a watchdog.
- **Observability:** Grafana dashboard filters run results, agent output, token usage, and timings by `pipeline_runs.id`.
- **Local inference:** prompts are processed by Ollama on the host machine; no cloud LLM API is configured.

## Architecture

```text
n8n form
  -> mask input -> create run
  -> Dispatcher -> validate and log
  -> route: needs_input / skipped, or continue
  -> Analyst -> validate and log
  -> Reviewer -> validate and log
  -> compose result -> close run -> result form

Agent/API failures -> masked error -> failed attempt -> failed run
Unexpected execution failures -> Error Workflow
Stale executions -> watchdog
```

The Reviewer returns a verdict but does not automatically trigger another Analyst revision cycle. The pipeline has four Docker Compose services on one internal network. Published ports are bound to `127.0.0.1`.

![Grafana dashboard](docs/img/grafana-dashboard.png)

## Stack

| Layer | Technology |
|---|---|
| Orchestration and forms | n8n `2.50.7` |
| Local inference | Ollama `0.40.21`, `qwen3.5:9b` |
| State and audit history | PostgreSQL `17.11` |
| Dashboards | Grafana OSS `13.3.2` |
| Runtime | Docker Compose |
| Automation and checks | Bash, Python, GitHub Actions |

## Requirements

- Docker Desktop with WSL2 or Docker Engine with Docker Compose v2.
- NVIDIA GPU with 12 GB VRAM and a container-capable driver.
- About 10 GB of free disk space for images, model files, and persistent data.
- Git and Bash. Python 3.11+ and `jq` are required for the repository checks.

The model is downloaded separately after the containers start.

## Quick start

```bash
git clone https://github.com/danarieel/orkestra.git
cd orkestra

git config core.hooksPath .githooks
cp -n .env.example .env
```

Edit `.env` and replace every `CHANGE_ME` value. Use letters and digits only for passwords because Compose treats dollar signs as variable interpolation. Keep `.env` private.

Start the stack and download the model:

```bash
docker compose up -d
docker compose exec ollama ollama pull qwen3.5:9b
```

Open n8n at [http://localhost:5678](http://localhost:5678) and complete the setup below.

## n8n setup

1. Create the n8n owner account.
2. Create a PostgreSQL credential:
   - Host: `postgres`
   - Port: `5432`
   - Database: `orkestra`
   - Username and password: values from `.env`
   - SSL: disabled
3. Import the workflow exports in this order. Import the Error Workflow first because the main pipeline references it.

   ```bash
   docker compose cp workflows/error-handler.json n8n:/tmp/error-handler.json
   docker compose exec -T n8n n8n import:workflow --input=/tmp/error-handler.json

   docker compose cp workflows/pipeline-v0.json n8n:/tmp/pipeline-v0.json
   docker compose exec -T n8n n8n import:workflow --input=/tmp/pipeline-v0.json

   docker compose cp workflows/dispatcher-v0.json n8n:/tmp/dispatcher-v0.json
   docker compose exec -T n8n n8n import:workflow --input=/tmp/dispatcher-v0.json

   docker compose cp workflows/watchdog.json n8n:/tmp/watchdog.json
   docker compose exec -T n8n n8n import:workflow --input=/tmp/watchdog.json
   ```

   `dispatcher-v0` is a standalone Dispatcher test form. The standalone `analyst-v0`, `reviewer-v0`, and `smoke-test` workflows are optional test benches, not dependencies of the main pipeline.
4. In `pipeline-v0`, select the imported Error Workflow under **Settings → Error workflow** if n8n did not link it automatically.
5. Select the PostgreSQL credential in every PostgreSQL node.
6. Publish `pipeline-v0` and open its **Production URL**. Submit a test thought.

The n8n owner account, credentials, Error Workflow reference, and publishing are UI setup steps. They are not stored in the workflow exports.

## Operations

- **Dashboard:** [http://localhost:3000/dashboard/orkestra](http://localhost:3000/dashboard/orkestra). The `run` variable filters panels by `pipeline_runs.id`.
- **Stack snapshot:** `./scripts/snapshot.sh`.
- **Database backup:** `bash scripts/backup-db.sh`. Archives are kept by default. To retain only the latest seven per database, run `PRUNE_BACKUPS=1 KEEP=7 bash scripts/backup-db.sh`; this deletes older archives.
- **Restore verification:** `bash scripts/restore-check.sh`. Run with no active pipeline executions; it restores dumps into temporary databases, compares key tables, and removes only those temporary databases.
- **Workflow updates:** importing files is not automatic. After pulling repository changes, re-import the updated workflow exports, re-check the Error Workflow reference and credentials, publish the workflow, and run a smoke test.

See [docs/operations.md](docs/operations.md) for the full maintenance procedure.

## Security and privacy

- All service ports are published on loopback (`127.0.0.1`), not on external interfaces.
- The input form accepts up to 4,000 characters. Inputs, agent outputs, and errors are best-effort masked before being written to application audit tables.
- n8n execution payload persistence is disabled for successful, failed, progress, and manual executions. n8n still stores operational metadata; metadata and error summaries may contain operational text.
- The PII and secret scanners are heuristic controls, not a complete DLP system. Review screenshots, logs, exports, and backups manually before sharing.
- Backups contain application data and encrypted n8n credentials. Keep them in access-controlled storage.

Read [docs/security.md](docs/security.md) before sharing data or changing retention settings.

## Limitations

- Model requests are serialized: one request at a time and one model kept in GPU memory.
- A 9B model can produce incorrect or invented details. Treat the output as a draft and review it before acting.
- The Reviewer flags issues but does not run an automatic revision loop.
- n8n credentials are not included in exports and must be configured manually.
- n8n forms do not provide application-level authentication. The current deployment is intended for local use only.
- Healthchecks verify service readiness, not that every application credential is valid.

## Documentation

- [How it works](docs/how-it-works.md) — workflow lifecycle, n8n data, model calls, and database schema.
- [Operations](docs/operations.md) — updates, backups, restore checks, and diagnostics.
- [Security and privacy](docs/security.md) — masking, execution history, Git hygiene, and incident response.
- [Contribution guide](CONTRIBUTING.md) — development workflow and checks.
- [Changelog](CHANGELOG.md) — release history.

## License

MIT. See [LICENSE](LICENSE).
