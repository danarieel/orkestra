# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Executor agent (second stack) — creates artifacts from approved plans
- Revision cycle: Reviewer → Analyst (max 3 iterations, separate counter from retries)
- Benchmark harness for model comparison (gemma4:26b-a4b, qwen3.6:35b-a3b)
- Evidence quotes in Reviewer issues (invented_facts, plan_too_vague, type_mismatch)
- API version pipeline (`pipeline-api`) with webhook trigger and API key auth
- Healthchecks for n8n and Grafana services
- Auto-creation of `grafana_ro` role in Postgres init script
- CI pipeline (GitHub Actions): lint, gitleaks secret scan, compose smoke-test
- CHANGELOG.md, docs/ideas.md, docs/deferred-questions.md, expanded docs/glossary.md
- ER diagram (mermaid) in docs/img/er.mmd

### Changed
- Analyst `think=true` only for question/idea types (disabled for improvement/bug)
- Reviewer `think=false`, `num_predict=1500` (was 6000 with think=true)
- Dispatcher retry policy: 2 attempts, 3s pause (only agent with retries)
- Unified error path: all Error outputs → `Finish run failed` + `Form Failed`

### Fixed
- Failed agent attempts now logged to `agent_tasks` (status=failed, error text)
- Check nodes for empty/truncated Ollama responses (`done_reason=stop`, non-empty content)
- Error Workflow (Error Trigger) marks runs `failed` by `n8n_execution_id`
- Watchdog cron marks stuck runs `failed` (>15 min)
- Telemetry disabled: `N8N_DIAGNOSTICS_ENABLED=false`, Grafana analytics off
- GPU offload issue: `scripts/check-gpu.sh` verifies `ollama ps` shows GPU layers

## [0.1.0] - 2026-12-01

### Added
- Full pipeline: Dispatcher → Analyst → Reviewer via n8n workflows
- PostgreSQL schema: `agents`, `pipeline_runs`, `agent_tasks` (jsonb I/O, tokens, timings)
- Dispatcher v2: 5 types (idea, improvement, bug, question, other) with schema-enforced JSON
- Analyst with type-specific prompts (v4), thinking enabled for open-ended types
- Reviewer v0: verdicts approved/revise/reject with reason codes and issues
- All agent attempts logged to `agent_tasks` (success and failure)
- Check nodes validating Ollama response structure
- Unified error branch with `Finish run failed` and error page
- Error Workflow (Error Trigger) + scheduled watchdog for stuck runs
- Grafana dashboard with `run` variable filtering all panels
- Scripts: `export-workflows.sh`, `check-prompts.sh`, `check-gpu.sh`, `snapshot.sh`, `check-secrets.sh`, `backup-db.sh`
- Pre-commit secret leak hook (`.githooks/pre-commit` + `check-secrets.sh`)
- Pinned Docker image versions with SHA256 digests
- Healthchecks for PostgreSQL and Ollama
- PostgreSQL backup with restore verification
- Bilingual README (RU/EN) with architecture diagram and Grafana screenshots
- CONTRIBUTING.md with commit rules, secrets, testing, backup guidelines
- LICENSE (MIT), .env.example, .gitignore, .gitattributes (LF)

### Security
- Pre-commit hook scans staged diff against `.env` values
- Telemetry disabled in n8n and Grafana
- `.env` in `.gitignore`, no secrets in history (verified)
- Grafana read-only role `grafana_ro` for dashboard datasource