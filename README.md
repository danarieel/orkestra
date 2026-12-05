# Orkestra

[EN](#english) | [RU](#русский)

## English

Orkestra is an experimental, self-hosted, single-machine LLM workflow built with n8n, Ollama, PostgreSQL, and Grafana. It turns a submitted idea, improvement, bug report, or question into a structured response reviewed by three sequential LLM stages.

> **Status:** local experimental environment, not production-ready infrastructure. The project has no application-level authentication for its public n8n forms, no multi-host orchestration, and no high-availability design.

### Description

The active pipeline accepts a text submission, classifies it, generates an answer or implementation plan, and asks a reviewer model to check the result. PostgreSQL stores a masked application audit trail. Grafana provides a dashboard over that history.

The agents are prompt-and-schema stages inside n8n workflows, not independent services or autonomous processes. Ollama provides local inference; no paid or cloud LLM provider is required.

### Stack

| Component | Purpose | Pinned image / runtime |
|---|---|---|
| n8n | Forms, workflow orchestration, HTTP calls | `n8nio/n8n:2.50.7` |
| Ollama | Local model inference | `ollama/ollama:0.40.21` |
| Model | Dispatcher, Analyst, Reviewer | `qwen3.5:9b` (pulled separately) |
| PostgreSQL | Application audit data and n8n state | `postgres:17.11-alpine` |
| Grafana OSS | Read-only operational dashboard | `grafana/grafana-oss:13.3.2` |
| Runtime | Local containers and persistent volumes | Docker Compose |
| Checks | Tests, workflow validation, security scanning | Python 3.12, Bash, jq, GitHub Actions |

### Architecture

All services run on one Docker host. Container-to-container traffic uses the Compose project network. Published service ports bind to loopback only.

```mermaid
flowchart TD
    U[User form] --> N[n8n pipeline]
    N --> M[Input validation and PII masking]
    M --> D[Dispatcher prompt]
    D -->|HTTP| O[Ollama local inference]
    O --> DV[Dispatcher validation]
    DV --> A[Analyst prompt and validation]
    A -->|HTTP| O
    A --> R[Reviewer prompt and validation]
    R -->|HTTP| O
    R --> F[Compose result and finish run]
    F --> U2[Result form]
    N -->|masked audit writes| P[(PostgreSQL: orkestra)]
    E[n8n Error Workflow] -->|sanitized failure| P
    W[Watchdog] -->|orphan cleanup| P
    G[Grafana] -->|read-only queries| P
    N <--> P
    N -->|execution state| PN[(PostgreSQL: n8n)]
```

The Compose stack contains four services: `postgres`, `ollama`, `n8n`, and `grafana`. PostgreSQL hosts two databases: `orkestra` for application tables and `n8n` for n8n's own state. The Grafana datasource uses the `grafana_ro` role.

![n8n workflow](docs/img/n8n-canvas.png)

![Grafana dashboard](docs/img/grafana-dashboard.png)

#### Historical run examples

| Successful run (127) | Failed run (130) | Successful run (133) |
|---|---|---|
| ![Successful run 127](docs/img/run-127-ok.png) | ![Failed run 130](docs/img/run-130_failed.png) | ![Successful run 133](docs/img/run-133_ok.png) |

These screenshots show historical Grafana records, not guaranteed outcomes for every execution.

### Agent Roles

| Stage | Responsibility | Output |
|---|---|---|
| Dispatcher | Classifies the submission as `idea`, `improvement`, `bug`, `question`, or `other`; can request clarification | Validated classification and short summary |
| Analyst | Answers questions or creates a bounded diagnostic / implementation plan | Structured JSON validated against the Analyst contract |
| Reviewer | Checks classification and plan quality, invented facts, and project fit | `approved`, `revise`, or `reject` with issues |

Stages execute sequentially against the configured local model. Ollama `think` is enabled for Analyst requests classified as `question` and `idea`. The Reviewer does not automatically send a rejected plan back to the Analyst. A `revise` verdict is presented to the user; it is not an automated revision loop.

### Workflow Lifecycle

1. The n8n form accepts a submission. The input Code node validates type, non-empty content, and the 4,000-character limit, then prepares a masked audit representation.
2. The workflow creates a `pipeline_runs` row with status `running` and the n8n execution ID.
3. Dispatcher calls Ollama. The response is checked for completion, valid JSON, allowed fields, and bounded values.
4. The masked Dispatcher attempt is persisted. Inputs classified as `other` or requiring clarification stop with `skipped` or `needs_input`.
5. Analyst and Reviewer run sequentially. Their responses are validated and masked before audit persistence.
6. The workflow stores the combined result and marks the run `succeeded`. Handled agent failures are recorded as failed attempts and close the run as `failed`.
7. The n8n Error Workflow handles unexpected execution failures. The watchdog is deliberately conservative: it only closes old `running` rows that have no n8n execution ID. It does not declare a still-identified execution failed merely because it is long-running.

Retries are configured on the Dispatcher, Analyst, and Reviewer HTTP calls. These retries repeat inference requests; they do not provide exactly-once execution or deduplicate repeated form submissions. A user submitting the same form twice creates two runs.

### Database

The application database is initialized by scripts in `db/` on first creation of the PostgreSQL data volume. Existing installations use versioned SQL migrations from `db/migrations/`; run them with `bash scripts/migrate-db.sh` after reviewing the SQL and taking a backup.

| Table | Purpose |
|---|---|
| `agents` | Agent registry and prompt/model metadata |
| `pipeline_runs` | One row per pipeline execution and its final status/result |
| `agent_tasks` | One row per agent stage attempt, including status, error, token counts, and duration |
| `schema_migrations` | Applied migration versions |

Run states include `pending`, `running`, `succeeded`, `failed`, `cancelled`, `needs_input`, and `skipped`. Agent attempt states include `pending`, `running`, `succeeded`, `failed`, and `invalid_output`.

The application schema uses foreign keys, check constraints, and a unique key on `(run_id, stage, attempt)`. This prevents duplicate attempt numbers within a run, but does not make an entire form submission idempotent.

### Configuration

1. Copy `.env.example` to `.env`.
2. Replace every `CHANGE_ME` value with a unique local secret.
3. Use letters and digits in Compose-interpolated secret values; an unescaped dollar sign can be interpreted as variable substitution.
4. Keep `.env` and backups out of Git. Do not change `N8N_ENCRYPTION_KEY` after n8n has stored credentials.
5. Set `TZ` to the desired IANA timezone.

The PostgreSQL passwords are applied when the data volume is initialized. Changing environment values later does not rotate existing database roles automatically. Rotate credentials using an explicit database procedure and update dependent services together.

### Quick Start

Requirements:
- Docker Engine or Docker Desktop with Docker Compose v2.
- NVIDIA GPU and compatible container runtime for the configured GPU inference path.
- Git, Bash, Python 3.11+, and `jq` for repository checks.
- Sufficient disk space for container images, model weights, and persistent volumes.

```bash
git clone https://github.com/danarieel/orkestra.git
cd orkestra
bash scripts/setup-hooks.sh
cp -n .env.example .env
# Edit .env and replace every CHANGE_ME value.
docker compose config --quiet
docker compose up -d
docker compose exec ollama ollama pull qwen3.5:9b
```

Open n8n at [http://localhost:5678](http://localhost:5678), create the owner account, and configure a PostgreSQL credential for host `postgres`, port `5432`, database `orkestra`, and the application credentials from `.env`. Import `workflows/error-handler.json` first, then `workflows/pipeline-v0.json` and `workflows/watchdog.json`. Select the Error Workflow in the main workflow settings, bind the PostgreSQL credential to its Postgres nodes, and publish the main pipeline.

The standalone Dispatcher workflow and the Analyst, Reviewer, and smoke-test exports are optional test workflows. n8n owner setup, credentials, Error Workflow assignment, and workflow publishing are manual UI operations; they are not provisioned by Compose.

Open Grafana at [http://localhost:3000](http://localhost:3000). Use the admin password configured in `.env`.

### Operations

Useful commands:

```bash
docker compose ps
docker compose logs --tail 100 n8n
docker compose logs --tail 100 ollama
./scripts/snapshot.sh
bash scripts/check-gpu.sh
bash scripts/migrate-db.sh
bash scripts/backup-db.sh
bash scripts/restore-check.sh
```

- Open Grafana at [http://localhost:3000](http://localhost:3000) and select the Orkestra dashboard (UID: `52b25875-b6ce-4fe8-83db-3f4a69f6d1ed`). The dashboard URL slug remains unverified until the Grafana HTTP API smoke check can run.
- The snapshot script prints container state, model placement, recent run summaries, and selected logs. Review its output before sharing it.
- Workflow exports are updated manually with `bash scripts/export-workflows.sh`; stale export pruning is opt-in via `PRUNE_STALE=1`.
- Backup pruning is opt-in via `PRUNE_BACKUPS=1 KEEP=7`. Do not enable it without an explicit retention policy.
- Restore verification creates temporary databases and removes only those temporary databases. Run it while no active workflows are executing.

See [docs/operations.md](docs/operations.md) and [docs/scripts.md](docs/scripts.md) for the full runbook.

### Backup and Restore

`bash scripts/backup-db.sh` creates compressed logical dumps of both `orkestra` and `n8n`, validates gzip integrity, and stores them under `backups/` with restrictive local permissions. Retention pruning is disabled by default.

`bash scripts/restore-check.sh` restores the latest dumps into uniquely named temporary databases and compares selected table row counts. This is a useful smoke check, not a complete restore certification: it does not compare every row or prove that encrypted n8n credentials can be decrypted. Preserve the matching `N8N_ENCRYPTION_KEY` with protected recovery material. Never test restore by overwriting the live databases or deleting existing volumes.

### Testing

Run the repository checks locally:

```bash
python3 -m py_compile src/*.py
python3 -m unittest discover -s tests -p 'test_*.py' -v
for file in scripts/*.sh .githooks/pre-commit db/*.sh tests/*.sh; do bash -n "$file"; done
bash scripts/check-secrets-test.sh
bash scripts/check-prompts.sh
python3 -m src.pii_mask --check-files workflows/*.json .env.example
python3 -m src.pii_mask --check-history
cp .env.example .env
docker compose config --quiet
```

Remove the temporary `.env` file after Compose validation if it was created solely for the check. GitHub Actions runs lint, JSON/YAML validation, Compose configuration, prompt parity, full-history Gitleaks/PII scans, isolated pre-commit regression tests, and PostgreSQL backup/restore smoke checks. Grafana provisioning/API checks run when the pinned Grafana image is available from its registry; otherwise CI records NOT-RUN. CI intentionally does not start n8n or Ollama and does not validate GPU inference or live n8n workflow execution.

### Security

- Compose publishes service ports only on `127.0.0.1`. The Compose network is shared by default and is not an isolated `internal: true` network.
- `no-new-privileges:true` is enabled. Containers retain image-defined users and capabilities; this is not a complete least-privilege profile.
- n8n execution input/output persistence is disabled. Application audit fields are masked on a best-effort basis before PostgreSQL writes.
- The PII scanner detects common token formats, credential assignments, email addresses, phone numbers, and IPv4 addresses. Heuristic scanning can miss secrets and can produce false positives; it is not a DLP guarantee.
- n8n credentials are encrypted at rest using `N8N_ENCRYPTION_KEY`. Backups contain application data and encrypted credentials.
- n8n forms do not provide application-level authentication. Loopback port binding is appropriate for a local single-user setup, not for exposing the instance to a LAN or the public Internet.
- Keep Docker, the host OS, and pinned images updated through reviewed version changes. Inspect workflow exports and screenshots before sharing them.

See [docs/security.md](docs/security.md) for threat boundaries and incident handling.

### Limitations

- Experimental single-host deployment; no HA, horizontal scaling, or production SLOs.
- No application-level authentication or authorization for the pipeline form.
- No exactly-once delivery, submission deduplication, or durable external message queue.
- Ollama inference is local and sequential, with a single configured model loaded at a time.
- LLM output can be incomplete, incorrect, or fabricated even when it satisfies JSON Schema.
- Retries are bounded HTTP retries, not a general retry scheduler or compensation mechanism.
- Watchdog cleanup intentionally avoids marking identified n8n executions failed without checking their live state. It only handles old orphan rows with no execution ID.
- Restore verification checks selected table counts, not full database equivalence or application-level credential recovery.
- Grafana exposes history-derived views; dedicated queue depth, provider error-rate, and resource metrics are not currently implemented.
- CI does not start n8n or Ollama, exercise GPU inference, or execute the live n8n workflow. Local model and UI validation remain manual.

### Troubleshooting

| Symptom | Check |
|---|---|
| n8n is unavailable | `docker compose ps`, then `docker compose logs --tail 100 n8n` |
| Ollama request fails | Check `docker compose logs --tail 100 ollama`, model availability, and GPU placement |
| Pipeline stops at an agent | Inspect the latest `pipeline_runs` row and corresponding `agent_tasks.error` |
| Grafana dashboard is empty | Check datasource health, `grafana_ro` grants, and whether the selected run exists |
| Workflow changes do not appear | Re-import the export, re-bind credentials, confirm Error Workflow, and publish |
| Database schema is outdated | Take a backup, inspect pending SQL, then run `bash scripts/migrate-db.sh` |

### License

MIT. See [LICENSE](LICENSE).

---

## Русский

Orkestra — экспериментальный self-hosted LLM-конвейер для одной машины на базе n8n, Ollama, PostgreSQL и Grafana. Он превращает идею, предложение улучшения, баг-репорт или вопрос в структурированный результат, который последовательно проверяют три LLM-этапа.

> **Статус:** локальная экспериментальная среда, не production-ready. У публичных n8n-форм нет application-level authentication, нет multi-host orchestration и высокой доступности.

### Описание

Конвейер принимает текст, классифицирует его, формирует ответ или план реализации и передаёт результат модели Reviewer. PostgreSQL хранит замаскированный audit trail приложения, Grafana показывает историю.

Агенты — это prompt-and-schema этапы внутри n8n workflow, а не отдельные сервисы или автономные процессы. Ollama обеспечивает локальный inference; платный или облачный LLM-провайдер не требуется.

### Стек

| Компонент | Назначение |
|---|---|
| n8n | Формы, orchestration workflow и HTTP-вызовы |
| Ollama | Локальный inference |
| `qwen3.5:9b` | Общая модель Dispatcher, Analyst и Reviewer |
| PostgreSQL 17 | Audit data приложения и состояние n8n |
| Grafana OSS | Read-only операционный dashboard |
| Docker Compose | Локальные контейнеры и постоянные volumes |
| Python 3.12, Bash, jq, GitHub Actions | Тесты, проверка workflow и security scanning |

Версии образов и runtime указаны в таблице Stack выше; модель скачивается отдельно.

### Архитектура

Все сервисы работают на одном Docker-хосте. Внутренний трафик проходит через Compose network, опубликованные порты привязаны к loopback.

В Compose работают четыре сервиса: `postgres`, `ollama`, `n8n` и `grafana`. PostgreSQL содержит две базы: `orkestra` для таблиц приложения и `n8n` для собственного состояния n8n. Datasource Grafana использует read-only роль `grafana_ro`.

Схема обработки:

1. Пользователь отправляет форму n8n.
2. Workflow проверяет входные данные и маскирует PII для audit trail.
3. Dispatcher классифицирует обращение.
4. Analyst формирует ответ или ограниченный диагностический/implementation plan.
5. Reviewer проверяет классификацию, качество плана, выдуманные факты и соответствие проекту.
6. Результат возвращается пользователю; замаскированная история сохраняется в PostgreSQL.
7. Error Workflow и Watchdog обрабатывают сбои и старые orphan-записи; Grafana читает историю с read-only доступом.

Изображения workflow и dashboard в английском разделе показывают текущую структуру интерфейса. Примеры запусков — исторические записи Grafana, а не обещание одинакового результата для каждого запуска.

### Роли этапов

| Этап | Ответственность | Результат |
|---|---|---|
| Dispatcher | Классификация в `idea`, `improvement`, `bug`, `question` или `other`; может запросить уточнение | Проверенная классификация и краткое резюме |
| Analyst | Ответ на вопрос или ограниченный диагностический/implementation plan | JSON по контракту Analyst |
| Reviewer | Проверка классификации и качества плана, выдуманных фактов и соответствия проекту | `approved`, `revise` или `reject` с замечаниями |

Этапы выполняются последовательно на локальной модели. Ollama `think` включается для запросов Analyst, классифицированных как `question` и `idea`. Reviewer не отправляет отклонённый план Analyst автоматически. Вердикт `revise` показывается пользователю и не запускает цикл автоматической переработки.

### Жизненный цикл workflow

1. Форма n8n принимает текст. Code node проверяет тип, непустое содержимое и лимит 4 000 символов, затем готовит маскированную audit-версию.
2. В `pipeline_runs` создаётся запись со статусом `running` и ID выполнения n8n.
3. Dispatcher вызывает Ollama; ответ проверяется на завершённость, корректный JSON, разрешённые поля и ограничения значений.
4. Попытка Dispatcher сохраняется в маскированном виде. Категория `other` или необходимость уточнения останавливают обработку со статусом `skipped` или `needs_input`.
5. Analyst и Reviewer запускаются последовательно; ответы проверяются и маскируются перед записью в audit trail.
6. Итог сохраняется, а запуск получает статус `succeeded`. Обработанные ошибки агентов записываются как failed attempts.
7. Отдельный Error Workflow сохраняет очищенные сведения об ошибке. Watchdog очищает старые orphan-записи по безопасным правилам.

### Конфигурация и запуск

Перед запуском проверьте актуальные переменные в `.env.example` и инструкции в [docs/operations.md](docs/operations.md). Не коммитьте настоящий `.env`, credentials, дампы или персональные данные.

Базовая последовательность:

```bash
cp .env.example .env
docker compose config -q
docker compose up -d
docker compose ps
```

Ollama требует доступной модели; скачайте её отдельно в соответствии с инструкцией проекта. Состояние сервисов и подробные команды обслуживания описаны в [docs/operations.md](docs/operations.md), описание внутренней логики — в [docs/how-it-works.md](docs/how-it-works.md), термины — в [docs/glossary.md](docs/glossary.md), SQL-скрипты — в [docs/scripts.md](docs/scripts.md).

### Операции, backup и restore

Перед миграцией или обновлением базы сделайте резервную копию. Скрипты обслуживания находятся в `scripts/`; миграции БД выполняются через:

```bash
bash scripts/migrate-db.sh
```

Restore проверяйте на отдельном экземпляре/копии, не поверх единственной рабочей базы. Текущая проверка восстановления сверяет выбранные количества строк, но не доказывает полную эквивалентность БД и не восстанавливает автоматически credentials приложения.

Не используйте `docker compose down -v` при обычном обслуживании: volumes содержат состояние PostgreSQL, n8n и Ollama.

### Тестирование

Запустите локальные проверки из README и workflow CI. CI проверяет код, экспорт workflow, SQL и скрипты, а также выполняет security checks. Он не запускает n8n или Ollama, не выполняет GPU inference и не исполняет живой workflow. Проверка модели и UI остаётся ручной.

### Безопасность

- Публичные n8n-формы не имеют application-level authentication: не публикуйте их в недоверенной сети.
- Порты сервисов должны оставаться на loopback, если отдельно не настроена защищённая точка входа.
- В PostgreSQL хранится маскированная история; это не гарантия полной анонимизации.
- Для Grafana используется read-only роль.
- Не помещайте secrets, credentials, реальные пользовательские обращения и дампы в Git.
- Перед публикацией изменений проверяйте workflow exports и скриншоты.
- Threat boundaries и порядок реагирования описаны в [docs/security.md](docs/security.md).

### Ограничения

- Экспериментальная однохостовая установка без HA, горизонтального масштабирования и production SLO.
- Нет application-level authentication/authorization для формы pipeline.
- Нет exactly-once delivery, дедупликации submissions или durable внешней очереди.
- Ollama inference локальный и последовательный; одновременно загружается одна настроенная модель.
- LLM может вернуть неполный, неверный или выдуманный ответ даже при валидной JSON Schema.
- Повторы HTTP-запросов ограничены и не являются полноценным scheduler или механизмом компенсации.
- Watchdog осторожно обрабатывает старые orphan-записи без execution ID; он не объявляет известные активные n8n executions ошибочными без проверки состояния.
- Restore verification проверяет отдельные количества строк, а не полную эквивалентность приложения.
- Grafana показывает историю; отдельные метрики глубины очереди, ошибок провайдера и ресурсов пока не реализованы.
- CI не запускает живые n8n/Ollama workflow и GPU inference.

### Диагностика

| Симптом | Проверка |
|---|---|
| n8n недоступен | `docker compose ps`, затем `docker compose logs --tail 100 n8n` |
| Ollama не отвечает | `docker compose logs --tail 100 ollama`, доступность модели и GPU |
| Pipeline останавливается на агенте | Последняя запись `pipeline_runs` и соответствующий `agent_tasks.error` |
| Dashboard Grafana пустой | Состояние datasource, grants `grafana_ro` и наличие выбранного запуска |
| Изменения workflow не появились | Повторный импорт export, привязка credentials, Error Workflow и публикация |
| Схема БД устарела | Сначала backup, затем проверка SQL и `bash scripts/migrate-db.sh` |

### Лицензия

MIT. См. [LICENSE](LICENSE).
