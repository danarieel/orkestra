# Changelog

## [Unreleased]

### Added
- GitHub Actions CI for workflow integrity, prompt synchronization, shell syntax, and Docker Compose validation.
- Repository integrity tests for workflow node references, SQL invariants, and deployment configuration.

### Fixed
- Added strict Dispatcher response validation before field mapping and fixed invalid `=type` / `=summary` output keys.
- Corrected Dispatcher failure logging to use the same stage identifier as successful Dispatcher tasks.
- Increased the watchdog stale-run threshold to 35 minutes to match the configured worst-case request/retry budget.
- Made workflow exports collision-safe and staged; stale export pruning is now opt-in.
- Extended restore verification to both PostgreSQL databases, including n8n workflow, credential, and execution tables.
- Updated Analyst and Reviewer project context to reflect the existing Grafana dashboard.
- Added runtime validation of Analyst and Reviewer outputs, including required fields and cross-field invariants.


All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-02

### Added
- Pipeline form → Dispatcher → Analyst → Reviewer
- PostgreSQL logging (`pipeline_runs`, `agent_tasks`)
- Retries and error branch
- Error Workflow and watchdog
- Grafana dashboard with the `grafana_ro` role
- Backups with restore check (`scripts/backup-db.sh`, `scripts/restore-check.sh`)
- Healthchecks for all four services
- Pinned image versions
- Pre-commit secret check
