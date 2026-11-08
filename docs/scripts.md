# Скрипты и команды Orkestra

Все команды выполняются из `~/orkestra`.

## Состояние стека
**Когда:** проверить, что всё живо
**Команда:**
```bash
docker compose ps
```
**Ждём:** 4 контейнера `running`, у postgres и ollama `healthy`
**Если не так:** `docker compose logs --tail 50 <сервис>`

## Поднять и остановить
**Команда:**
```bash
docker compose up -d
docker compose down
```
**Ждём:** при `up -d` пересоздаётся только изменившееся
**Если не так:** никогда не добавлять `-v` к `down`, это стирает данные

## Последние записи в базе
**Команда:**
```bash
docker compose exec postgres sh -c "psql -U \$POSTGRES_USER -d orkestra -c \"SELECT id, pipeline_name, input->>'thought' AS thought, result->>'type' AS type FROM pipeline_runs ORDER BY id DESC LIMIT 5;\""
```
**Ждём:** до 5 строк с мыслью и типом
**Если не так:** пустая мысль значит старая запись (до добавления `input`)

## GPU и модель
**Команда:**
```bash
docker compose exec ollama nvidia-smi
docker compose exec ollama ollama ps
```
**Ждём:** видна RTX 4070 Ti; у модели `100% GPU`
**Если не так:** процент CPU значит, что модель не влезла в VRAM

## Экспорт воркфлоу в Git
**Команда:**
```bash
docker compose exec -T n8n n8n export:workflow --all --pretty --output=/tmp/all.json
docker compose cp n8n:/tmp/all.json workflows/all.json
grep -ci "password" workflows/all.json
```
**Ждём:** `Successfully exported N workflows`, а `grep` даёт `0`
**Если не так:** `grep` не ноль, значит не коммитить, найти что попало в файл

## Сохранить изменения в Git
**Команда:**
```bash
git status
git add -A
git commit -m "Описание"
git push
```
**Ждём:** `git status` перед коммитом без `.env`; после пуша `up to date`
**Если не так:** строка `ahead of origin` значит, что пуш не сделан