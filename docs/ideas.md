# Ideas & Roadmap (v0.2+)

Collected from project history (ai-context.md, deferred tasks, discussions).

---

## v0.2 — Executor Stack & Revision Cycle

### Executor (second pipeline)
- **Trigger**: Reviewer verdict = `approved` → Executor creates artifacts
- **Agents table**: describe stages as data (`type=executor`, `order`, `prompt_ref`), not hardcoded in workflow
- **Artifacts**: files, scripts, configs, docker-compose snippets, SQL migrations
- **Storage**: PostgreSQL `artifacts` table (run_id, stage, path, content, metadata)
- **n8n**: new workflow `executor-v0`, agent_id=4 in `agents`

### Revision Cycle (Reviewer → Analyst loop)
- **revise**: return to Analyst with Reviewer's issues (do NOT rephrase Dispatcher's thought)
- **Max 3 iterations** — counter in `agent_tasks` (`revision_attempt`), separate from JSON retry counter (`retry_count`)
- **After limit**: status `failed`, report to owner
- **n8n logic**: `If (reviewer.verdict == 'revise' AND revision_attempt < 3)` → increment → Analyst → Reviewer
- **DB**: `agent_tasks` needs `revision_attempt` column (default 0)

### Evidence Quotes in Reviewer
- Every `issue` must include `evidence_quote` from plan/thought
- Code-node validation: `issue.evidence_quote` substring of `plan.text` or `thought.text`
- Schema: add `evidence_quote` to each issue object

---

## v0.2 — Models & Benchmarking

### Candidate Models (post-release, via benchmark harness)
| Model | Size | VRAM | Notes |
|---|---|---|---|
| `gemma4:26b-a4b` | 16 GB | ~16 GB | MoE, good reasoning |
| `qwen3.6:35b-a3b` | 24 GB | ~24 GB | MoE, strong code |

### Risks
- **Mixed GPU/CPU offload**: if VRAM full → layers on CPU → 10x slowdown
- **Long reasoning**: `think=true` can hit `num_predict` limit (7000 → `done_reason=length`)
- **WSL2 memory limit**: `.wslconfig` `memory=16GB` may cap container
- **keep_alive**: model stays on CPU after offload until `keep_alive` expires

### Benchmark Harness (`scripts/benchmark.sh`)
- Input: `tests/*-cases.md` (dispatcher, analyst, reviewer)
- Metrics per model: quality (pass/fail per case), latency (p50/p95), VRAM peak, tokens/sec
- Output: `tests/benchmarks/<model>-<date>.json`
- CI: run on schedule or manual dispatch

---

## v0.2 — API Version (`pipeline-api`)

- Separate workflow `pipeline-api` (webhook trigger)
- n8n credentials: API key header validation
- Request format: no `think`, different structured output schema
- README warning: **data leaves machine** (if external LLM API used)
- Use case: integrate with external tools, CI/CD, chatops

---

## v0.2 — Infrastructure Hardening

- [ ] Healthchecks for n8n (`/healthz`) and Grafana (`/api/health`)
- [ ] Auto-create `grafana_ro` role in `01-schema.sql` or dedicated init script
- [ ] Verify `scripts/backup-db.sh` restore test in CI
- [ ] Clean VM install test: `docker compose up` → import `workflows/*.json` → smoke test
- [ ] ER diagram (mermaid) in `docs/img/er.mmd` → render to PNG for README
- [ ] GitHub Actions CI: lint, gitleaks, compose up + smoke test

---

## v0.2 — Documentation

- [ ] `CHANGELOG.md` (Keep a Changelog) — **DONE**
- [ ] `docs/glossary.md` — expand with 1-2 line definitions tied to project
- [ ] `private/deferred-questions.md` — capture 9 open questions from history
- [ ] `docs/how-it-works.md` — verify accuracy vs current pipeline
- [ ] README: remove placeholders, add "What broke" section (items 8-10)
- [ ] Screenshots in `docs/img/` (already have: n8n-canvas, grafana-dashboard, run-127-ok, run-130_failed, run-133_ok)

---

## Deferred from v0.1 (Not Done)

- [ ] gitleaks in pre-commit (template scanner, December)
- [ ] `scripts/save` command (export workflows + check-secrets + commit)
- [ ] CI (GitHub Actions) — if time permits

---

## Post-v0.2 Ideas

- Multi-model routing (classifier → pick model by task type)
- Human-in-the-loop approval UI (n8n form for `revise`/`reject` details)
- Artifact versioning & diffing in Executor
- Cost tracking (tokens × model pricing, even if local)
- Distributed Ollama (multiple workers, queue)