# Security and privacy

## Git protection

- Keep `.env`, private keys, local databases, backups, snapshots, and personal notes out of Git.
- Enable the pre-commit hook with `git config core.hooksPath .githooks`.
- Run `bash scripts/check-secrets.sh` before committing.
- CI scans reachable Git history and current workflow exports for common credential and PII patterns.
- Findings include only a path, line number, and category. Matched values are never printed.

The scanner covers common bearer/API tokens, GitHub and cloud keys, JWTs, private-key blocks, secret assignments, email addresses, phone numbers, and IPv4 addresses. This is a practical baseline, not a complete DLP system.

Historical warnings remain for email-like project metadata in older workflow exports, one synthetic email fixture briefly introduced while testing the scanner, and benign credential-setup wording in older README revisions. These findings are allowlisted only at exact path/line locations; current-tree scanning remains strict. The scanner reports paths and categories without printing values. Current workflow exports have had owner metadata stripped; the aggregate `workflows/all.json` export is ignored and absent from the current tree. A numeric performance measurement in a removed notes file was previously misclassified as a phone number; the scanner now requires phone formatting or an explicit phone-field label. The repository does not rewrite shared Git history automatically. If historical workflow metadata contains personal data, verify the exposure privately and coordinate any history rewrite with collaborators.

## Application audit data

The pipeline validates form input as non-empty text of at most 4000 characters and applies the shared `prompts/audit-mask.js` sanitizer before writing user input, agent outputs, and error details to the Orkestra PostgreSQL audit tables. The same sanitizer is used by the global n8n error workflow. The snapshot script masks common identifiers and credentials before printing diagnostics.

Masking is best-effort. It does not reliably identify personal names, free-form postal addresses, every national identifier, arbitrary proprietary strings, or every credential format. Review data before sharing it outside the local machine.

## n8n execution history

The original form input is passed to local Ollama for processing, but Compose disables saving execution payloads on success, error, progress, and manual runs. n8n retains execution metadata for operational status, while sanitized application records in PostgreSQL remain the source for audit details. Execution metadata and error summaries may still contain operational text, so inspect them before sharing. The 336-hour pruning setting remains as a secondary retention limit. Disabling payload persistence also means failed executions cannot be replayed from the n8n UI; use the sanitized Orkestra records to diagnose failures.

Do not share raw n8n execution exports, screenshots, or database backups. Review screenshots manually because text embedded in images is outside the automated scanner's coverage.

## If a secret is found

1. Revoke or rotate the affected credential immediately.
2. Identify every system and backup that may contain the value.
3. Remove the value from the working tree and add a regression fixture using synthetic data.
4. Treat historical Git exposure as persistent. Removing a secret from the latest commit does not remove it from old commits.
5. Coordinate any history rewrite with repository collaborators; do not force-push shared branches as an automatic cleanup step.

## Backups

Backups contain application inputs, model outputs, n8n credentials (encrypted by n8n), and execution metadata. They are created with restrictive local permissions and are ignored by Git. Store off-machine copies only in encrypted, access-controlled storage.


## Runtime and recovery boundaries

The Compose network is the default project network, not an `internal: true` network. Service ports are bound to loopback, which limits host exposure but does not create per-service network segmentation. The current deployment is intended for a trusted local machine only.

The watchdog does not terminate n8n executions. It only marks old `running` application rows as failed when their n8n execution ID is absent. It intentionally leaves rows with a known execution ID untouched because the workflow does not verify live execution state against the separate n8n database.
