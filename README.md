# Orkestra

[English](#english) | [Русский](#русский)

## Русский

Orkestra — самохостинговый конвейер из локальных LLM-агентов. Диспетчер классифицирует сырую мысль, Аналитик разбирает её на план, Ревьюер проверяет результат (approved / revise / reject). n8n управляет процессом, Ollama запускает модель локально, PostgreSQL хранит историю каждого запуска и попытки агентов, Grafana показывает дашборд.

**Статус:** v0.1 Release. Работает: форма, Диспетчер, Аналитик, Ревьюер, запись запусков и попыток в PostgreSQL, повторы, ветка ошибки, Error Workflow, сторож зависших запусков, дашборд Grafana, бэкапы с проверкой восстановления, pre-commit проверка секретов.

![n8n canvas](docs/img/n8n-canvas.png)
![Дашборд Grafana](docs/img/grafana-dashboard.png)

### Дашборды

Статус запусков, токены и время вызовов агентов — на дашборде Grafana по адресу `http://localhost:3000/dashboard/orkestra`. Экспорт дашборда: `grafana/dashboards/orkestra.json`. При первом запуске роль `grafana_ro` создаётся автоматически при инициализации тома Postgres.

Переменная `run` (селектор сверху) фильтрует все панели: «Итог запуска», «Что видел и что ответил агент», токены и время — только по выбранному `pipeline_runs.id`.

### Примеры

| Общий обзор | Конкретный запуск (run=127) | Запуск с ошибкой (run=130) |
|---|---|---|
| ![Обзор](docs/img/grafana-dashboard.png) | ![run-127-ok](docs/img/run-127-ok.png) | ![run-130-failed](docs/img/run-130_failed.png) |

### Инфраструктурные решения

- **Docker Compose для изоляции.** Четыре сервиса в одной внутренней сети, порты опубликованы только на `127.0.0.1`, данные на именованных томах, healthchecks у всех четырёх сервисов.
- **Образы закреплены тегами версий.** `postgres:17.11`, `ollama:0.40.21`, `n8n:2.50.7`, `grafana:13.3.2`.
- **PostgreSQL для состояния и истории.** Запуски, попытки агентов, токены, время и ошибки лежат в таблицах с ограничениями на уровне базы (`CHECK`, `UNIQUE`, внешние ключи), а входы и выходы агентов в `jsonb`.
- **Локальный Ollama.** Данные не покидают машину, облачных API нет. Очередь настроена под одну видеокарту на 12 ГБ: `NUM_PARALLEL=1`, одна модель в памяти.
- **Структурированные ответы.** Каждый агент отвечает JSON по схеме, форма ответа проверяется на уровне Ollama.

### Стек

| Слой | Технология |
|---|---|
| Контейнеризация | Docker Compose |
| Оркестрация | n8n (формы, воркфлоу; JavaScript только внутри Code-ноды) |
| Инференс | Ollama, модель `qwen3.5:9b` |
| Состояние | PostgreSQL 17 |
| Наблюдаемость | Grafana (дашборд по PostgreSQL, роль `grafana_ro`) |
| Автоматизация | Bash (`scripts/`), pre-commit hook проверки секретов |

### Архитектура

```
Форма n8n -> Create run (PostgreSQL) -> Диспетчер (Ollama, без рассуждений)
          -> Check Dispatcher -> If (нужна ли обработка?) -> Аналитик (Ollama, think по типу)
          -> Check Analyst -> Ревьюер (Ollama, без рассуждений) -> Check Reviewer
          -> Finish run -> страница результата

Ошибка вызова модели -> повтор (только Диспетчер) -> ветка ошибки -> статус "failed" + текст ошибки
Незакрытые запуски -> Error Workflow (по n8n_execution_id) и watchdog (старше 35 минут)
```

Таблицы: `agents` (реестр), `pipeline_runs` (один запуск), `agent_tasks` (одна попытка агента: вход, выход, токены, время, статус). Подробный разбор данных и нод: [docs/how-it-works.md](docs/how-it-works.md).

### Как запустить

Требования: Docker Desktop (WSL2) или Docker Engine с Compose v2, видеокарта NVIDIA с 12 ГБ памяти и драйвер с поддержкой контейнеров, около 10 ГБ на диске.

```bash
git clone https://github.com/danarieel/orkestra.git
cd orkestra
git config core.hooksPath .githooks
cp -n .env.example .env    # замени все значения CHANGE_ME (только буквы и цифры)
docker compose up -d
docker compose exec ollama ollama pull qwen3.5:9b
```

Дальше в n8n (`http://localhost:5678`):

1. Создай аккаунт владельца.
2. Создай credential Postgres: хост `postgres`, порт `5432`, база `orkestra`, пользователь и пароль из `.env`, SSL выключен.
3. Импортируй воркфлоу. Через CLI (рекомендуется) — строго в таком порядке, error-handler первым, на него ссылается pipeline-v0:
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
В `workflows/` также лежат отдельные тестовые стенды (`analyst-v0`, `reviewer-v0`, `smoke-test`): для работы конвейера они не нужны, используются для проверки промптов (`tests/`).

Если id error-handler в твоей n8n другой, выбери его в Settings → Error workflow у pipeline-v0. Базовая инфраструктура проверялась на чистой установке 2026-12-03. Изменения ветки `refactor/deep-cleanup` ещё не применены к работающему n8n: после ревью нужно отдельно импортировать обновлённые workflow и выполнить smoke-тест. Шаги в UI n8n (владелец, credential, Publish) не автоматизированы.
4. В нодах Postgres выбери созданный credential (host `postgres`, база `orkestra`). Нажми Publish, открой Production URL формы и отправь мысль.

Состояние стека одним блоком: `./scripts/snapshot.sh`.

### Бэкапы

- **Бэкап базы:** `bash scripts/backup-db.sh` — после изменений данных или перед релизом. Архивы в `backups/*.sql.gz` по умолчанию не удаляются; чтобы оставить последние 7 на каждую базу, явно запусти `PRUNE_BACKUPS=1 KEEP=7 bash scripts/backup-db.sh` (старые архивы будут удалены).
- **Проверка восстановления:** `bash scripts/restore-check.sh` — перед релизом или после бэкапа. Восстанавливает оба дампа во временные базы, сверяет ключевые таблицы Orkestra и n8n, затем удаляет только временные базы. Запускать, когда нет активных запусков.

### Что ломалось и как починил

1. **Пароли с `$` в `.env`.** Compose принял `$` за подстановку переменной, пароли обрезались, а PostgreSQL инициализировался с чужим паролем при статусе `healthy`. Пароль задаётся только при первом создании тома. Решение: пароли только из букв и цифр, пересоздание тома. Вывод: healthcheck не доказывает правильность учётных данных.
2. **Порт 11434 занят.** Контейнер Ollama не стартовал: нативная Ollama для Windows продолжала слушать порт после закрытия из трея. Нашёл процесс через `Get-NetTCPConnection`, завершил, отключил автозапуск.
3. **Модель «думает» слишком долго.** На тривиальный запрос 393 токена и 5,8 с против 6 токенов и 0,3 с с `think: false`. Диспетчер работает без рассуждений. Аналитик с рассуждениями (в ~11 раз дольше), потому что на фактических вопросах без них модель отвечала неверно, а с ними верно.
4. **Вводящие в заблуждение времена.** Нода HTTP Request отправляла пять запросов одновременно, Ollama ставила их в очередь (`NUM_PARALLEL=1`), а `total_duration` включал ожидание. Каждое «ожидание» точно равнялось времени предыдущего запроса, реальная скорость около 58 токенов в секунду. Вывод: измерять `eval_duration`, а не `total_duration`.
5. **Запуски зависали в `running`.** Сбой или ручная отмена оставляли запись незакрытой. Добавил ноды закрытия запуска, повторы (Retry On Fail) и ветку ошибки; проверил остановкой контейнера Ollama: запуск закрылся как `failed` за 14 с с текстом `getaddrinfo ENOTFOUND ollama`. Error Workflow и сторож отменённых вручную запусков добавлены.
6. **Структурированный вывод не гарантирует правду.** Схема JSON задаёт форму, но Аналитик возвращал пустые шаги у бага и выдумывал факты. Решение: промпт под каждый тип мысли, факты о проекте в контексте, набор эталонных случаев в `tests/`.
7. **Секреты в Git.** Добавил pre-commit hook, который ищет значения из `.env` в изменениях перед коммитом, и проверил его намеренной «утечкой».
8. **Тихий переход на процессор.** Пока фоновая игра держала видеопамять, модель загрузилась на 0 из 33 слоёв GPU и осталась на процессоре до конца `keep_alive`, даже после освобождения памяти. Скорость упала с 58 до 3,5 токена в секунду, один запуск шёл 15 минут. Нашёл по `ollama ps` (98% CPU) и строке `offloaded 0/33 layers` в логе. Решение: освободить видеопамять и перезапустить Ollama; добавил скрипт `scripts/check-gpu.sh`.

### Безопасность и приватность

- Перед записью в `pipeline_runs`, `agent_tasks` и глобальный Error Workflow входы, ответы агентов и ошибки проходят best-effort маскирование PII и ключей; длина формы ограничена 4000 символами.
- n8n может хранить исходный ввод в локальной истории Executions до 336 часов (14 дней); маскирование прикладной БД не переписывает историю n8n.
- Автоматический сканер не распознаёт все имена, адреса и идентификаторы. Перед публикацией снимки экрана, дампы и диагностические выводы нужно проверять вручную. Подробности: [docs/security.md](docs/security.md).

### Ограничения

- Одна видеокарта: запросы к модели обрабатываются строго по одному.
- Качество ответов зависит от модели на 9 млрд параметров: возможны выдуманные детали, финальную проверку делает человек.
- Credentials n8n не экспортируются, их нужно создать вручную после импорта воркфлоу.
- Формы n8n без аутентификации, порты слушают только `127.0.0.1`.
- Healthchecks в compose основаны на готовности сервиса к запросам, а не на корректности учётных данных.
- GitHub Actions CI проверяет workflow JSON и графы, тесты Python, синтаксис Bash, синхронизацию промптов, секреты и PII в истории Git, а также конфигурацию Docker Compose.
- Проверено на Windows 11 с Docker Desktop и WSL2.

### Лицензия

MIT, см. [LICENSE](LICENSE).

---

## English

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

If the error-handler workflow ID in your n8n differs, select it manually in pipeline-v0 Settings → Error workflow. The baseline infrastructure was verified on a clean install on 2026-12-03. Changes in `refactor/deep-cleanup` have not been applied to the running n8n instance: after review, import the updated workflows and run a smoke test separately. The n8n UI steps (owner, credential, Publish) remain manual.
4. Select the new credential in the Postgres nodes, click Publish, open the form's Production URL and submit a thought.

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
- n8n may retain the original form input in local execution history for up to 336 hours (14 days); application database masking does not rewrite n8n execution records.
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
