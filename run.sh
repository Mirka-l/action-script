#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python3 не найден. Установите Python 3 и запустите снова."
  exit 1
fi

if [ ! -d "venv" ]; then
  echo "Создаю виртуальное окружение..."
  python3 -m venv venv
fi

source "venv/bin/activate"

python pin_bot.py
