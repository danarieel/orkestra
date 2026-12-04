# Orkestra — внесение изменений (CONTRIBUTING)

## Коммиты
- Conventional Commits на английском: `feat`, `fix`, `docs`, `chore`, `refactor` с областью в скобках (например, `feat(dispatcher): ...`).
- Один смысл на коммит, готовым блоком `git add ... && git commit -m ...`.
- После коммита: `bash scripts/check-secrets.sh`, должен вывести `check-secrets: OK`.

## Ветки и теги
- `main` — стабильная ветка.
- Новая фича — ветка + pull request (или direct commit, если автор проекта).
- Теги релизов: `vX.Y.Z`.

## Секреты
- Реальные значения — только в `.env` (права 600).
- В `.env.example` — только `CHANGE_ME`.
- Перед коммитом: `bash scripts/check-secrets.sh`.

## Воркфлоу
- Источник правды — n8n (UI).
- Экспорт: `bash scripts/export-workflows.sh`, затем `bash scripts/check-prompts.sh`.

## Промпты
- Источник правды: `prompts/*.js` (Code-ноды) и `prompts/*.schema.json`.

## Тесты
- Структурные проверки репозитория: `python -m unittest discover -s tests -p 'test_*.py' -v`.
- Синтаксис скриптов: `bash -n scripts/*.sh`.
- Синхронизация промптов и экспортов: `bash scripts/check-prompts.sh` (нужен `jq`).
- Проверка Compose: `docker compose config --quiet`.
- Эталонные сценарии и замеры модели: `tests/*-cases.md`.
- Те же автоматические проверки запускаются GitHub Actions при push и pull request.

## Бэкапы
- `bash scripts/backup-db.sh`
- `bash scripts/restore-check.sh`

## Дашборд Grafana
- Правка в UI; экспорт JSON через Share -> Export -> без "export for sharing externally" в `grafana/dashboards/orkestra.json`.
