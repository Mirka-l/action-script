#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python3 не найден. Установите Python 3 и запустите снова."
  exit 1
fi

echo "Pulling latest changes from Git..."
git fetch --all

git pull --ff-only

if [ ! -d "venv" ]; then
  echo "Создаю виртуальное окружение..."
  python3 -m venv venv
fi

source "venv/bin/activate"

echo "Installing required Python packages..."
pip install --upgrade pip
pip install -r requirements.txt

echo "Update complete. You can restart the bot now."
