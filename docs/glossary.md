# Glossary — Orkestra Project Terms

Each term: 1–2 lines, tied to this project.

---

**контейнер** — изолированный процесс (postgres, ollama, n8n, grafana) в Docker, имеет свою ФС и сеть, управляется через `docker compose`.

**образ** — неизменяемый шаблон контейнера (например, `ollama/ollama:0.5.11@sha256:...`), закреплён в `docker-compose.yml` через digest для воспроизводимости.

**том (volume)** — именованное хранилище Docker (`postgres_data`, `ollama_models`, `n8n_data`, `grafana_data`), выживает при `down`, удаляется только `down -v`. Данные БД и модели живут здесь.

**compose** — `docker-compose.yml`: декларативное описание 4 сервисов, внутренней сети, томов, healthchecks, env-переменных. `docker compose up` поднимает весь стек.

**коммит** — атомарное изменение в Git (`git commit -m 'type(scope): message'`), подписывает работу за сессию. Правила: один логический шаг = один коммит, пуш в конце дня.

**репозиторий** — `git@github.com:danarieel/orkestra.git` (origin), хранит историю кода, воркфлоу (exported JSON), промпты, скрипты, документацию. Приватный до релиза v0.1, затем публичный.

**ветка** — `main` (единственная, защищённая). Фичи коммитятся прямо в main (проект одиночный), теги — релизы (`v0.1.0`).

**push** — `git push origin main` + `git push origin v0.1.0`. Перед пушем: pre-commit хук проверяет секреты (`check-secrets.sh`).

**credential** — в n8n: `Postgres account` (host `postgres`, user `n8n`, password из `.env`), `Ollama API` (base URL `http://ollama:11434`). Не хранятся в Git.

**воркфлоу** — n8n-граф (nodes + connections), экспортируется в `workflows/<name>.json` через `scripts/export-workflows.sh`. Источник правды — n8n UI, в Git — только экспорт.

**промпт** — системный промпт агента (файл в `prompts/*.md` или код в `prompts/*-prompt.js`). Версионируется в Git. Схема ответа ОБЯЗАНА совпадать с промптом (иначе модель молча выберет ближайшее разрешённое значение).

**pipeline_runs** — таблица: один запуск конвейера (id, input{thought,source}, status, started_at, n8n_execution_id, error, result{review}).

**agent_tasks** — таблица: одна попытка агента (run_id, agent_id, stage, attempt, status, input, output, tokens, duration_ms, error). Уникальность: `(run_id, stage, attempt)`.

**ретрай (retry)** — повтор вызова того же агента при невалидном JSON/ошибке транспорта. Счётчик `retry_count` в `agent_tasks`. Только у Диспетчера (2 попытки, 3с).

**ревизия (revision)** — возврат Аналитику после `revise` от Ревьюера. Счётчик `revision_attempt` (отдельно от ретрая), макс 3. Не переформулируем мысль Диспетчера.

**think** — режим рассуждений Ollama (`think=true`). Включён только для Аналитика типов `question` и `idea` (open-ended упирались в `num_predict=7000`). Для `improvement`/`bug` выключен.

**num_predict** — лимит токенов генерации. Диспетчер 400, Аналитик 6000, Ревьюер 1500. Check-нода валидирует `done_reason=stop`.

**Error Workflow** — n8n workflow с Error Trigger, помечает `pipeline_runs.status=failed` по `n8n_execution_id`. Ловит сбои вне HTTP-нод (JSON.parse, Code-нода).

**Watchdog** — крон в n8n (каждые 5 мин), находит запуски `running` старше 15 мин → `failed`.

**grafana_ro** — роль Postgres `READ ONLY` на БД `orkestra`, источник данных для Grafana дашборда. Создаётся в init-скрипте при первом `docker compose up`.

**structured output** — Ollama формат `format: json` + JSON Schema. Агент отвечает строго по схеме, n8n парсит через `JSON.parse(content)`.

**load_duration** — время загрузки модели в VRAM (мсек), возвращается Ollama в ответе. Холодный старт после 30+ мин простоя = большой `load_duration`.

**keep_alive** — как долго Ollama держит модель в VRAM после последнего запроса. По умолчанию 5м. Если VRAM занята — модель выгружается на CPU и там остаётся до конца `keep_alive`.

**check-secrets.sh** — pre-commit скрипт: сравнивает значения из `.env` с staged diff. Если нашли — блокирует коммит (`!!!`). Запускается через `.githooks/pre-commit` + `git config core.hooksPath .githooks`.