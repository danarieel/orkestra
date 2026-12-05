# Orkestra

[Русский](docs/readme-ru.md)

Orkestra is a self-hosted pipeline of local LLM agents. The Dispatcher classifies a raw thought, the Analyst turns it into a plan, and the Reviewer checks the result. n8n runs the process, Ollama serves the model locally, and PostgreSQL stores the history of every run and agent attempts. Grafana shows the dashboard.

**Status:** v0.1 Release. Working: form, Dispatcher, Analyst, Reviewer, run and agent-attempt logging to PostgreSQL, retries, error branch, Error Workflow, watchdog for stuck runs, Grafana dashboards, backups, pre-commit secret check.

![n8n canvas](docs/img/n8n-canvas.png)
![Grafana dashboard](docs/img/grafana-dashboard.png)

### Dashboards

Run statuses, agent tokens and call timings — on the Grafana dashboard at `http://localhost:3000/dashboard/orkestra`. Dashboard export: `grafana/dashboards/orkestra.json`. The `grafana_ro` read-only role is created automatically when the Postgres volume is first initialized.

The `run` variable (top selector) filters all panels: "Run result", "What the agent saw and answered", tokens and timing — only for the selected `pipeline_runs.id`.

### Examples

| Run result | Successful run (run=127) | Failed run (run=130) |
|---|---|---|
| ![Overview](docs/img/grafana-dashboard.png) | ![run-127-ok](docs/img/run-127-ok.png) | ![run-130-failed](docs/img/run-130_failed.png) |


### Infrastructure decisions

- **Docker Compose for isolation.** Four services on one internal network, ports published on `127.0.0.1` only, data on named volumes, healthchecks for all four services.
- **Images pinned by version tags.** `postgres:17.11`, `ollama:0.40.21`, `n8n:2.50.7`, `grafana:13.3.2`.
- **PostgreSQL for state and history.** Runs, agent attempts, tokens, timings and errors live in tables with database-level constraints (`CHECK`, `UNIQUE`, foreign keys); agent inputs and outputs are stored as `jsonb`.
- **Local Ollama.** Data never leaves the machine, no cloud APIs. The queue is tuned for a single 12 GB GPU: `NUM_PARALLEL=1`, one model in memory.
- **Structured outputs.** Every agent answers with JSON that follows a schema, and Ollama enforces the shape of the response.

### Stack

| Layer | Technology |
|---|---|
| Containerization | Docker Compose |
| Orchestration | n8n (forms, workflows; JavaScript only inside the Code node) |
| Inference | Ollama, model `qwen3.5:9b` |
| State | PostgreSQL 17 |
| Observability | Grafana (PostgreSQL via `grafana_ro` role) |
| Automation | Bash (`scripts/`), pre-commit secret-leak hook |

### Architecture

```
n8n form -> Create run (PostgreSQL) -> Dispatcher (Ollama, no reasoning)
         -> If (should it continue?) -> Analyst (Ollama, thinking on)
         -> Check Analyst -> Reviewer (Ollama, no reasoning) -> Check Reviewer
         -> Finish run -> result page

Model call error -> retry (Dispatcher only) -> error branch -> status "failed" + error text
Unfinished runs -> Error Workflow (by n8n_execution_id) and watchdog (older than 35 minutes)
```

Tables: `agents` (registry), `pipeline_runs` (one run), `agent_tasks` (one agent attempt: input, output, tokens, timings). A detailed walkthrough of data and nodes (in Russian): [docs/how-it-works.md](docs/how-it-works.md).

### Getting started

Requirements: Docker Desktop (WSL2) or Docker Engine with Compose v2, an NVIDIA GPU with 12 GB of memory and a container-capable driver, about 10 GB of disk space.

```bash
git clone https://github.com/danarieel/orkestra.git
cd orkestra
git config core.hooksPath .githooks
cp -n .env.example .env        # replace every CHANGE_ME value (letters and digits only)
docker compose up -d
docker compose exec ollama ollama pull qwen3.5:9b
```

Then in n8n (`http://localhost:5678`):

1. Create the owner account.
2. Create a Postgres credential: host `postgres`, port `5432`, database `orkestra`, user and password from `.env`, SSL off.
3. Import the workflows in this exact order (error-handler first, referenced by pipeline-v0):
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
`workflows/` also contains standalone test benches (`analyst-v0`, `reviewer-v0`, `smoke-test`): they are not needed to run the pipeline and are used to check prompts (`tests/`).

4. If the error-handler workflow ID in your n8n differs, select it manually in pipeline-v0 Settings → Error workflow.
5. Select the new credential in the Postgres nodes, click Publish, open the form's Production URL and submit a thought.

The clean-install baseline was verified on 2026-12-03. Importing workflow JSON is a separate step from pulling repository changes: existing n8n instances do not automatically receive workflow updates. After updating this repository, import the current workflow exports, verify the Error Workflow reference, and run a smoke test before relying on the updated pipeline. Owner setup, credential creation, and publishing remain manual n8n UI steps.

Stack state in one block: `./scripts/snapshot.sh`.

### Backups

- **Database backup:** `bash scripts/backup-db.sh` — after data changes or before a release. Archives in `backups/*.sql.gz` are not pruned by default; to keep only the latest seven per database, explicitly run `PRUNE_BACKUPS=1 KEEP=7 bash scripts/backup-db.sh` (older archives will be deleted).
- **Restore check:** `bash scripts/restore-check.sh` — before a release or after a backup. Restores both dumps into temporary databases, compares key Orkestra and n8n tables, then removes only those temporary databases. Run when no active runs are in progress.

### What broke and how I fixed it

1. **Passwords with `$` in `.env`.** Compose treated `$` as variable substitution, the passwords were truncated, and PostgreSQL initialized with the wrong password while reporting `healthy`. The password is set only when the volume is first created. Fix: letters and digits only, recreate the volume. Takeaway: a healthcheck does not prove the credentials are right.
2. **Port 11434 already in use.** The Ollama container would not start because the native Windows Ollama kept listening after being closed from the tray. I found the process with `Get-NetTCPConnection`, killed it and disabled autostart.
3. **The model thinks too long.** A trivial request took 393 tokens and 5.8 s, versus 6 tokens and 0.3 s with `think: false`. The Dispatcher runs without reasoning. The Analyst runs with reasoning (about 11x slower) because on factual questions the model answered wrongly without it and correctly with it.
4. **Misleading timings.** The HTTP Request node sent five requests at once, Ollama queued them (`NUM_PARALLEL=1`), and `total_duration` included the wait. Each wait matched the previous request's duration exactly, and the real speed was about 58 tokens per second. Takeaway: measure `eval_duration`, not `total_duration`.
5. **Runs stuck in `running`.** A failure or a manual cancel left the record open. I added run-closing nodes, retries (Retry On Fail) and an error branch, and verified it by stopping the Ollama container: the run closed as `failed` in 14 s with `getaddrinfo ENOTFOUND ollama`. Error Workflow and watchdog for manually cancelled runs are in place.
6. **Structured output does not guarantee truth.** A JSON schema fixes the shape, but the Analyst returned empty steps for a bug and invented facts. Fix: a prompt per thought type, project facts in the context, and a set of reference cases in `tests/`.
7. **Secrets in Git.** I added a pre-commit hook that scans the staged changes for values from `.env`, and verified it with a deliberate leak.
8. **Silent fallback to CPU.** While a background game held the VRAM, the model loaded with 0 of 33 layers on the GPU and stayed on the CPU until `keep_alive` expired, even after the memory was freed. Speed dropped from 58 to 3.5 tokens per second and one run took 15 minutes. I found it via `ollama ps` (98% CPU) and the `offloaded 0/33 layers` log line. Fix: free the VRAM and restart Ollama; I added `scripts/check-gpu.sh`.

### Security and privacy

- Inputs, agent outputs, and errors are best-effort masked before being written to `pipeline_runs`, `agent_tasks`, and the global Error Workflow; form input is limited to 4000 characters.
- n8n execution payload persistence is disabled for successful, failed, progress, and manual executions. n8n keeps execution metadata for operations; metadata and error summaries may still contain operational text. The 336-hour setting is a secondary pruning limit, not a promise that payloads are retained. See [docs/security.md](docs/security.md).
- Automated scanning cannot identify every name, postal address, or identifier. Review screenshots, dumps, and diagnostic output manually before sharing. See [docs/security.md](docs/security.md).

### Limitations

- One GPU: model requests are processed strictly one at a time.
- Answer quality depends on a 9B-parameter model: details may be invented, so a human does the final check.
- n8n credentials are not exported and must be created by hand after importing the workflows.
- n8n forms have no authentication; ports listen on `127.0.0.1` only.
- Healthchecks in compose are based on service readiness, not on credential validity.
- GitHub Actions CI validates workflow JSON and graphs, Python tests, Bash syntax, prompt synchronization, secrets and PII in Git history, and Docker Compose configuration.
- Tested on Windows 11 with Docker Desktop and WSL2.

### License

MIT, see [LICENSE](LICENSE).
