# Orkestra

Локальный конвейер из трёх LLM-агентов · Self-hosted pipeline powered by n8n, Ollama, PostgreSQL, and Grafana.

[English](#english) | [Русский](#русский)

---

## Русский

**Статус:** v0.1.0 · Локальный запуск на одной машине · MIT

![Воркфлоу n8n](docs/img/n8n-canvas.png)

## Содержание

- [Возможности](#возможности)
- [Архитектура](#архитектура)
- [Стек](#стек)
- [Требования](#требования)
- [Быстрый старт](#быстрый-старт)
- [Настройка n8n](#настройка-n8n)
- [Эксплуатация](#эксплуатация)
- [Безопасность и приватность](#безопасность-и-приватность)
- [Ограничения](#ограничения)
- [Документация](#документация)
- [Лицензия](#лицензия)

## Возможности

- **Диспетчер:** классифицирует ввод как `idea`, `improvement`, `bug`, `question` или `other`.
- **Аналитик:** отвечает на вопросы, диагностирует ошибки или составляет структурированный план реализации.
- **Ревьюер:** проверяет классификацию Диспетчера и результат Аналитика; возвращает вердикт `approved`, `revise` или `reject`.
- **История:** сохраняет каждый запуск и попытку агента, включая проверенный ответ, токены, время и ошибки.
- **Обработка сбоев:** проверяет ответы модели, записывает явные ошибки, использует Error Workflow n8n и watchdog для поиска зависших запусков.
- **Наблюдаемость:** дашборд Grafana фильтрует результат, ответы агентов, токены и время по `pipeline_runs.id`.
- **Локальный инференс:** запросы обрабатываются Ollama на локальной машине; облачный LLM API не настроен.

## Архитектура

```text
Форма n8n
  -> маскирование ввода -> создание запуска
  -> Диспетчер -> проверка и запись
  -> маршрут: needs_input / skipped или продолжение
  -> Аналитик -> проверка и запись
  -> Ревьюер -> проверка и запись
  -> сборка результата -> закрытие запуска -> форма результата

Сбой агента/API -> маскированная ошибка -> запись попытки -> failed-запуск
Неожиданный сбой выполнения -> Error Workflow
Зависшие выполнения -> watchdog
```

Ревьюер возвращает вердикт, но не запускает автоматический цикл исправления плана Аналитиком. Docker Compose подключает четыре сервиса к общей сети проекта. Опубликованные порты привязаны к `127.0.0.1`.

![Дашборд Grafana](docs/img/grafana-dashboard.png)

### Примеры запусков

| Успешный запуск (127) | Неуспешный запуск (130) | Успешный запуск (133) |
|---|---|---|
| ![Успешный запуск 127](docs/img/run-127-ok.png) | ![Неуспешный запуск 130](docs/img/run-130_failed.png) | ![Успешный запуск 133](docs/img/run-133_ok.png) |

Скриншоты показывают реальные записи Grafana: успешное выполнение, ошибку неполного ответа модели и успешное выполнение после изменения плана. Это примеры истории, а не гарантированные результаты каждого запуска.

## Стек

| Слой | Технология |
|---|---|
| Оркестрация и формы | n8n `2.50.7` |
| Локальный инференс | Ollama `0.40.21`, `qwen3.5:9b` |
| Состояние и история | PostgreSQL `17.11` |
| Дашборды | Grafana OSS `13.3.2` |
| Среда выполнения | Docker Compose |
| Автоматизация и проверки | Bash, Python, GitHub Actions |

## Требования

- Docker Desktop с WSL2 или Docker Engine с Docker Compose v2.
- NVIDIA GPU с 12 ГБ видеопамяти и драйвером с поддержкой контейнеров.
- Около 10 ГБ свободного места для образов, модели и постоянных данных.
- Git и Bash. Для проверок репозитория нужны Python 3.11+ и `jq`.

Модель скачивается отдельно после запуска контейнеров.

## Быстрый старт

```bash
git clone https://github.com/danarieel/orkestra.git
cd orkestra

git config core.hooksPath .githooks
cp -n .env.example .env
```

Открой `.env` и замени все значения `CHANGE_ME`. Для паролей используй только буквы и цифры: Compose воспринимает знак доллара как начало подстановки переменной. Не добавляй `.env` в Git.

Запусти стек и скачай модель:

```bash
docker compose up -d
docker compose exec ollama ollama pull qwen3.5:9b
```

Открой n8n: [http://localhost:5678](http://localhost:5678), затем выполни настройку ниже.

## Настройка n8n

1. Создай аккаунт владельца n8n.
2. Создай credential PostgreSQL:
   - Host: `postgres`
   - Port: `5432`
   - Database: `orkestra`
   - Имя пользователя и пароль: значения из `.env`
   - SSL: выключен
3. Импортируй workflow в указанном порядке. Сначала Error Workflow, поскольку на него ссылается основной конвейер.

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

   `dispatcher-v0` — отдельная тестовая форма Диспетчера. Отдельные `analyst-v0`, `reviewer-v0` и `smoke-test` — необязательные тестовые стенды, они не нужны основному конвейеру.
4. В `pipeline-v0` выбери импортированный Error Workflow в **Settings → Error workflow**, если n8n не связал его автоматически.
5. Выбери созданный PostgreSQL credential во всех Postgres-нодах.
6. Опубликуй `pipeline-v0`, открой его **Production URL** и отправь тестовую мысль.

Создание владельца, credential, привязка Error Workflow и публикация выполняются вручную в интерфейсе n8n. Эти настройки не входят в экспорт workflow.

## Эксплуатация

- **Дашборд:** [http://localhost:3000/dashboard/orkestra](http://localhost:3000/dashboard/orkestra). Переменная `run` фильтрует панели по `pipeline_runs.id`.
- **Снимок состояния стека:** `./scripts/snapshot.sh`.
- **Бэкап баз:** `bash scripts/backup-db.sh`. Архивы по умолчанию сохраняются. Чтобы оставить последние семь архивов на каждую базу, запусти `PRUNE_BACKUPS=1 KEEP=7 bash scripts/backup-db.sh`; старые архивы будут удалены.
- **Проверка восстановления:** `bash scripts/restore-check.sh`. Запускай при отсутствии активных выполнений: скрипт восстанавливает дампы во временные базы, сравнивает ключевые таблицы и удаляет только эти временные базы.
- **Обновление workflow:** импорт файлов не выполняется автоматически. После получения изменений репозитория повторно импортируй актуальные workflow, проверь Error Workflow и credentials, опубликуй workflow и выполни smoke-тест.

Полная процедура: [docs/operations.md](docs/operations.md).

## Безопасность и приватность

- Все порты сервисов опубликованы только на loopback (`127.0.0.1`), а не на внешние интерфейсы.
- Форма принимает до 4000 символов. Перед записью в таблицы аудита входы, ответы агентов и ошибки проходят best-effort маскирование.
- Сохранение execution payloads в n8n отключено для успешных, неуспешных, промежуточных и ручных запусков. Операционные метаданные n8n сохраняются; в них и сводках ошибок может оставаться служебный текст.
- Сканеры PII и секретов используют эвристики и не являются полноценной DLP-системой. Перед публикацией вручную проверяй скриншоты, логи, экспорты и бэкапы.
- Бэкапы содержат данные приложения и зашифрованные credentials n8n. Храни их в защищённом месте с ограниченным доступом.

Перед передачей данных или изменением сроков хранения прочитай [docs/security.md](docs/security.md).

## Ограничения

- Запросы к модели выполняются последовательно: один запрос за раз, одна модель остаётся в видеопамяти.
- Модель на 9 млрд параметров может ошибаться и выдумывать детали. Считай ответ черновиком и проверяй его перед использованием.
- Ревьюер отмечает проблемы, но не запускает автоматический цикл исправления.
- Credentials n8n не входят в экспорт и настраиваются вручную.
- Формы n8n не обеспечивают аутентификацию на уровне приложения. Текущая конфигурация рассчитана только на локальное использование.
- Healthcheck проверяет готовность сервиса, но не корректность всех учётных данных приложения.

## Документация

- [Как это работает](docs/how-it-works.md) — жизненный цикл workflow, данные n8n, вызовы модели и схема БД.
- [Эксплуатация](docs/operations.md) — обновления, бэкапы, проверка восстановления и диагностика.
- [Безопасность и приватность](docs/security.md) — маскирование, история выполнений, Git и реагирование на утечки.
- [Глоссарий](docs/glossary.md) — термины и компоненты проекта.
- [Скрипты обслуживания](docs/scripts.md) — миграции, диагностика и проверки.
- [Руководство по участию](CONTRIBUTING.md) — процесс разработки и проверки.
- [История изменений](CHANGELOG.md) — изменения релизов.

## Лицензия

MIT. См. [LICENSE](LICENSE).

---

## English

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

The Reviewer returns a verdict but does not automatically trigger another Analyst revision cycle. Docker Compose connects all four services to the project network. Published ports are bound to `127.0.0.1`.

![Grafana dashboard](docs/img/grafana-dashboard.png)

### Run examples

| Successful run (127) | Failed run (130) | Successful run (133) |
|---|---|---|
| ![Successful run 127](docs/img/run-127-ok.png) | ![Failed run 130](docs/img/run-130_failed.png) | ![Successful run 133](docs/img/run-133_ok.png) |

These screenshots show actual Grafana records: a successful execution, an incomplete model response, and a successful execution after the plan was adjusted. They are historical examples, not guaranteed outcomes for every run.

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
   - Use the PostgreSQL account configured in `.env`.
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
- [Glossary](docs/glossary.md) — project terms and components.
- [Maintenance scripts](docs/scripts.md) — migrations, diagnostics, and checks.
- [Contribution guide](CONTRIBUTING.md) — development workflow and checks.
- [Changelog](CHANGELOG.md) — release history.

## License

MIT. See [LICENSE](LICENSE).