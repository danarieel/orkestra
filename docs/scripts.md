# Скрипты и команды Orkestra
Все команды выполняются из `~/orkestra`.
## Коммит после каждого работающего шага
```Shell
git add -A
git status 
git commit -m "comment"
```
В конце сессии:
```Shell
git status 
git push
```

## Состояние стека
**Когда:** проверить, что всё живо
```bash
docker compose ps
```
**Ждём:** 4 контейнера `running`, у postgres и ollama `healthy`
**Если не так:** `docker compose logs --tail 50 <сервис>`

## Поднять и остановить docker-compose
```bash
docker compose up -d
docker compose down
```
**Ждём:** при `up -d` пересоздаётся только изменившееся
**Если не так:** никогда не добавлять `-v` к `down`, это стирает данные

## Последние записи в базе
Диспетчер:
```bash
docker compose exec postgres sh -c "psql -U \$POSTGRES_USER -d orkestra -c \"SELECT id, pipeline_name, input->>'thought' AS thought, result->>'type' AS type FROM pipeline_runs ORDER BY id DESC LIMIT 5;\""
```
**Ждём:** до 5 строк с мыслью и типом
**Если не так:** пустая мысль значит старая запись (до добавления `input`)

Аналитик:
```Shell
docker compose exec postgres sh -c "psql -U \$POSTGRES_USER -d orkestra -x -c \"SELECT id, input->>'type' AS type, result->>'needed' AS needed, result->>'rationale' AS rationale, result->'steps' AS steps, result->>'revised_idea' AS revised_idea, result->>'answer' AS answer FROM pipeline_runs WHERE pipeline_name = 'analyst-test' ORDER BY id DESC LIMIT 4;\""
```

## GPU и модель
```bash
docker compose exec ollama nvidia-smi
docker compose exec ollama ollama ps
```
**Ждём:** видна RTX 4070 Ti; у модели `100% GPU`
**Если не так:** процент CPU значит, что модель не влезла в VRAM

## Экспорт воркфлоу в Git
```bash
docker compose exec -T n8n n8n export:workflow --all --pretty --output=/tmp/all.json
docker compose cp n8n:/tmp/all.json workflows/all.json
grep -ci "password" workflows/all.json
```
**Ждём:** `Successfully exported N workflows`, а `grep` даёт `0`
**Если не так:** `grep` не ноль, значит не коммитить, найти что попало в файл

## Сохранить изменения в Git
```bash
git status
git add -A
git commit -m "Описание"
git push
```
**Ждём:** `git status` перед коммитом без `.env`; после пуша `up to date`
**Если не так:** строка `ahead of origin` значит, что пуш не сделан

## Проверка по значениям
```Shell
cd ~/orkestra
grep -E 'PASSWORD|KEY' .env | cut -d= -f2- | while read -r v; do
  grep -rlF --exclude-dir=.git --exclude=.env -- "$v" . && echo "!!! секрет найден в файле выше"
done
```
Что здесь происходит:
- `grep -E 'PASSWORD|KEY' .env` берёт из `.env` только строки с этими словами;
- `cut -d= -f2-` оставляет значение после знака `=`;
- `while read` перебирает значения по одному;
- внутренний `grep -rlF` ищет это значение во всех файлах (кроме `.git` и самого `.env`) и выводит только **имена** файлов, не сами секреты (`-F` значит «искать как есть», без шаблонов).

## Проверка по шаблонам (для ключей, которых ещё нет в `.env`):
```Shell
grep -rnE 'sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY|Bearer [A-Za-z0-9._-]{20,}' --exclude-dir=.git .
```
Это форматы популярных ключей: OpenAI-подобные, GitHub, AWS, приватные ключи, заголовки Bearer. Список неполный. Взрослое решение называется **gitleaks**: готовый сканер с поддерживаемой базой шаблонов, который запускается сам перед каждым коммитом.