# Orkestra Contribution Guide

## Branches and commits

- Keep `main` stable. Work on a dedicated branch and open a pull request.
- Use Conventional Commits in English: `feat`, `fix`, `docs`, `chore`, or `refactor` with a scope.
- Keep commits focused and do not include local state, credentials, personal data, or database dumps.

## Local setup

- Use Docker Compose v2, Bash, Python 3.11+, and jq.
- Copy `.env.example` to `.env`; use unique local values and keep `.env` out of Git.
- Enable the repository hook once per clone with `bash scripts/setup-hooks.sh`. The script is idempotent and sets `core.hooksPath` to `.githooks` while applying executable permissions.

## Local Git hooks

Run `bash scripts/setup-hooks.sh` once after cloning or checking out a worktree. It configures `.githooks` and ensures the hook and maintenance scripts are executable. The pre-commit hook blocks staged secret and unapproved email findings.

## Workflow source of truth

- n8n UI is the runtime source of truth for workflows.
- `prompts/*.js` are the source files for prompt Code nodes.
- Export workflows with `bash scripts/export-workflows.sh`.
- Verify prompt parity with `bash scripts/check-prompts.sh`.
- Never commit credential exports or real execution data.

## Security and privacy

- Run `bash scripts/check-secrets.sh` before committing.
- CI scans reachable Git history for common secret formats, PII patterns, and local-data artifacts.
- Security findings report locations and categories only; never paste secret values into issues or logs.
- The PII masker is best-effort. Pipeline audit fields are sanitized before PostgreSQL persistence. n8n execution payload persistence is disabled for successful, failed, progress, and manual executions; execution metadata and error summaries may still contain operational text. The 336-hour pruning setting is a secondary cleanup limit, not a payload-retention promise. Review free-form text and screenshots manually before publishing. See [docs/security.md](docs/security.md).
- Rotate any credential found in Git. Removing it from the latest commit does not remove it from repository history.

## Tests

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

Add synthetic fixtures for parser and masking tests. Never use real customer records, tokens, credentials, or database dumps as fixtures.

## Database changes

- Keep schema changes explicit and reviewable.
- Do not modify or delete existing volumes during development.
- Add versioned SQL migrations for existing installations; init scripts run only on first volume creation.
- Apply migrations with `bash scripts/migrate-db.sh` after reviewing the SQL and taking a backup.
- Test backup and restore behavior against disposable databases before changing production procedures.
- Update the schema and documentation together when constraints or table fields change.
