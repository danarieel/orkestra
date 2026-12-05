# Changelog

## [Unreleased]

### Changed
- Standardized English and Russian README structure and language navigation; corrected the documented three-agent workflow and added an operations runbook.

### Added
- Python PII masking and redacted secret scanning for staged changes and reachable Git history.
- n8n audit-payload sanitization before Orkestra database writes and global error logging, including a 4000-character input limit.
- Shared Dispatcher response validation for the standalone form workflow and the main pipeline.
- GitHub Actions quality checks and repository integrity tests.
- Versioned transactional PostgreSQL migrations and a non-destructive migration runner.
- Synthetic integration tests for backup archive safety and migration-runner idempotency.
- Updated n8n, Grafana, and Ollama to current pinned releases; enabled n8n environment-access and settings-permission hardening.
- Hardened Grafana run filters against SQL injection and removed prompt text and account metadata from dashboard variables/exports.
- Made PostgreSQL healthchecks wait for both databases, protected Grafana password handling, and disabled automatic backup pruning by default.
- Added strict JSON output size limits and rejected unexpected fields from Dispatcher, Analyst, and Reviewer.

### Fixed
- Corrected Dispatcher field mappings and added strict runtime validation for Dispatcher, Analyst, and Reviewer outputs.
- Increased the watchdog timeout to 35 minutes to cover the configured model request budget.
- Made workflow export non-destructive by default and hardened backup/restore verification for both databases.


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
