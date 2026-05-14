#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

if [ -n "$VENV_DIR" ] && [ -f "$VENV_DIR/bin/activate" ]; then
  source "$VENV_DIR/bin/activate"
fi

python3 pin_bot.py
