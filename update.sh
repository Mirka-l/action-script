#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

echo "Pulling latest changes from Git..."
git fetch --all

git pull --ff-only

echo "Installing required Python packages..."
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt

echo "Update complete. You can restart the bot now."
