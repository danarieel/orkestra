#!/usr/bin/env bash
# Блокирует коммит, если значение секрета из .env попало в изменения, готовые к коммиту.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

if [ ! -f .env ]; then
  echo "check-secrets: .env не найден, проверка пропущена"
  exit 0
fi

# Всё, что сейчас попадёт в коммит
staged_diff=$(git diff --cached -U0 --no-color)

found=0
while IFS= read -r value; do
  # Пустое значение совпало бы с чем угодно, пропускаем
  [ -z "$value" ] && continue
  if grep -qF -- "$value" <<< "$staged_diff"; then
    echo "!!! check-secrets: значение секрета из .env попало в коммит"
    found=1
  fi
done < <(grep -E 'PASSWORD|KEY' .env | cut -d= -f2-)

if [ "$found" -ne 0 ]; then
  echo "Коммит отменён. Найди файл (git diff --cached), убери секрет и повтори."
  exit 1
fi

echo "check-secrets: OK"