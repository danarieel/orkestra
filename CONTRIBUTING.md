# Orkestra — внесение изменений

## Правила коммитов
- Используйте Conventional Commits: `feat(сф): ...`, `fix`, `docs`, `chore`, `refactor`
- Один смысл на коммит, готовым блоком `git add ... && git commit -m ...`
- После коммита: `git push`

## Branches & Tags
- Работайте в ветках `main` только для горячих фиксов
- Создавайте ветку для новой функции, мердж через pull request (или direct commit, если вы автор проекта)
- Теги релизов: `v0.1.0`, `v0.2.0` и т.д.

## Не трогать руками
- `workflows/*.json` — источник правды n8n. Меняйте через `scripts/export-workflows.sh` или UI
- `.env` — значения секретов прописывайте только в `.env.example`, реальные значения должны оставаться в `.env` с правами 600
- `prompts/*.md` / `prompts/*.js` — хранятся в `prompts/`, export-workflows.sh вытаскивает их в workflows

## Секреты
- Запускайте `bash scripts/check-secrets.sh` перед каждым `git commit`
- Если скрипт напечатал `check-secrets: OK` — можно коммитить
- Ни в коем случае не коммитьте пароли, ключи, токены

## Тестирование
- Замеры производительности: `tests/dispatcher-cases.md`, `tests/analyst-cases.md`, `tests/reviewer-cases.md`
- При добавлении новых тестов запускайте `bash scripts/export-workflows.sh` и проверьте `grep -ci "password" workflows/*.json`

## Бакапы
- При любых изменениях данных (новые модели, настройки) делайте бэкап: `bash scripts/backup-db.sh`
- Проверяйте восстановление: `bash scripts/restore-check.sh`

## Добавление дашборда
- Данные для дашборда хранятся в `grafana/dashboards/orkestra.json`
- Экспорт: через UI n8n или `docker compose exec -T n8n n8n export:dashboard ...`
- Рендер PNG: используйте браузер `http://localhost:3000/dashboard/orkestra` и сохраните снимок экрана в `docs/img/`
- Добавьте ссылку в README (раздел «Дашборды» / «Dashboards»)
